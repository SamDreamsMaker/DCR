# DCR v2 — critique of the proposal and improved version

This document follows [original-proposal.md](original-proposal.md) ("v1"). It first lists the defects found in v1, then describes the improved version that was actually implemented and tested. The measured results are in [report.md](report.md), the user guide in [README.md](../README.md).

**What is kept from v1:** the principle ("the model chooses what to ask for, the engine determines exactly what that means"), the absence of any LLM in the engine, nested redirects, global deduplication, cycle detection, explicit limits, atomicity, independence from MCP, and validation by a second agent.

---

## 1. Defects of v1

They are ordered from the most serious to the most minor. The first four prevented the system from working as specified.

### 1.1 Blocking defects

**D1. The agent has no way of knowing what to ask for.** Ids are opaque (`A`, `Zj`, `124`), the manifest holds only paths and versions, and `inspect_context` requires the id to be known already. Yet v1 asks the second agent to "determine by itself which resources to request". The exploration that DCR wants to remove is only moved to a place where no tool helps with it.
→ v2: every resource carries a mandatory description, and a `catalog` tool lists them with their estimated size — in full on a small base, by levels on a large one (§2.8).

**D2. The notation contradicts itself.** The grammar of §4 splits into maximal groups: `AB12cd` gives `AB`, `12`, `cd`. But the example of §5.3 and §6.1 reads the redirect `AB8Zj` as "A, B, 8, Zj" and `aB` as "a, B". With the grammar of §4, `AB` is *a single* file named `AB`. Without a separator, two neighboring references of the same kind (two files, or two redirects: is `898` `8` then `98`?) cannot be expressed.
→ v2: a separator is mandatory between two references.

**D3. Case-sensitive ids do not hold on disk.** `files/A.md` and `files/a.md` designate the same file on NTFS (the disk of this project) as on APFS by default. The example of v1 cannot exist on this machine.
→ v2: lowercase ids only; two paths that differ only by case are refused at validation.

**D4. The savings are sought in the wrong place.** Compacting the request (`A124a8B98Zj8`) saves a few tokens; the content returned amounts to thousands. And the assumption "fewer calls = fewer round trips" does not hold on a small base, because the client runs its reads in parallel: on 27 documents, plain exploration (20 to 28 tool calls) took 9.25 model requests on average, against 8.25 with DCR (2 to 4 calls). The gap only appears at scale: on 270 documents, 14.75 requests against 8.75. v1 senses this in §11, but its design optimizes the notation all the same.
→ v2: a readable notation rather than a compact one; the effort goes where the cost is (selectivity, output format, number of tool definitions).

### 1.2 Design defects

**D5. The output contract inflates the context.** Putting the text in a JSON field `"context": "…"` escapes every line break and every quotation mark, and the metadata is repeated on each call.
→ v2: the output meant for the model is plain text preceded by a single header line. The typed JSON contract still exists (`--json`), for programs.

**D6. Three copies of the same information, and versions kept by hand.** The id of a redirect appears in the file name, in the manifest key and in its own JSON; every resource has a `version` number that nobody will increment reliably, and on which the cache would depend.
→ v2: a single file, `dcr.json`, holds ids, paths, descriptions and sequences. No manual version: SHA-256 hashes are computed.

**D7. The resolution cache cannot be both useful and correct.** To guarantee "never a stale result", every dependency must be read and hashed again — that is, all the work the cache was meant to avoid must be redone. A cache based on modification dates would be fast but would break the guarantee (a change of the same size within the same timestamp granularity). Yet the full resolution of the test corpus takes 0.4 to 2.8 ms.
→ v2: no cache. The guarantees the cache had to hold (a change visible at once, transitive invalidation, deleted resource) are kept in the form of tests.

**D8. Variable metadata would break determinism.** A resolution time or a cache indicator in the answer would make two identical answers differ byte for byte — which also harms the model's prompt cache.
→ v2: the output contains neither date nor duration. Measurements go to a separate log (`DCR_LOG`).

**D9. The default limits ignore the client.** Claude Code caps the result of an MCP tool at 25,000 tokens by default: beyond that, "never a silent truncation" no longer depends on the engine.
→ v2: a default limit of 48,000 bytes, about 21,000 tokens according to the measured calibration (2.3 bytes per token).

**D10. Session tracking (§11) is risky and unspecified.** A state kept on the server side does not know that the conversation has been compacted.
→ v2: a stateless `exclude` parameter. The model declares what it still has in context; the engine guesses nothing and lists what it left out.

**D11. One error at a time, with no hint.** Every faulty reference costs a round trip.
→ v2: all unknown references are reported together, with deterministic suggestions ("did you mean"), never applied automatically.

**D12. Too many tools exposed.** Every tool definition is sent again with each request. `validate_context` serves the author of the base, not the agent that consults it.
→ v2: two MCP tools (`catalog`, `resolve`), 674 estimated tokens in total. `validate` and `plan` stay in the CLI.

**D13. Hostile content is handled only by an instruction.** Nothing prevents a document from imitating a boundary between documents, or from passing itself off as another one.
→ v2: the boundary tag is derived from the hash of the result. A document cannot contain it: if it does, the resolution fails.

**D14. A repeated redirect can explode.** If each level includes the next one twice, 15 levels make 16,384 expansions.
→ v2: a redirect that has already been expanded is not expanded again (it cannot add anything, deduplication being global); the same graph resolves in fewer than 40 visited references.

**D15. A parallel documentation base drifts.** Copying the documents into `dcr/files/` creates a second source of truth.
→ v2: the manifest points to existing files, wherever they are under the root. DCR is an index, not a copy.

### 1.3 Defects of the validation protocol

**D16. A single run per method is not a measurement**, the author grades their own work, and the ban on exploring relies on the agent's obedience.
→ v2: a grading grid written before any run and applied by script, two repetitions, compliance with the instructions checked on the transcripts, and a variant where the client really forbids the other tools.

**D17. The comparison forgets the simplest alternative.** An `INDEX.md` file with one line per document, followed by parallel reads, already offers selectivity without any tool.
→ v2: three methods compared — plain exploration, index + read, DCR.

### 1.4 Minor defects

- `008` and `8` being distinct: a trap without benefit, which disappears with readable names.
- The document mixes a mission brief, a specification and a procedure over 1,000 lines, and asks for six reports. v2 produces three.
- "Redirect" describes a named set of documents poorly; the term is kept to stay aligned with v1.

---

## 2. Specification of v2 (as implemented)

### 2.1 Model

- **Context file**: a text document, treated as opaque data.
- **Redirect**: a named set of references (files or other redirects).
- **Sequence**: the list of references requested by the agent.
- **Catalog**: the list of everything that exists, with description and estimated size.

### 2.2 Notation

```ebnf
sequence     = { sep }, ref, { sep, { sep }, ref }, { sep } ;
ref          = file_ref | redirect_ref ;
file_ref     = id ;
redirect_ref = "@", id ;
id           = id_start, { id_start | "-" | "_" } ;   (* 1 to 48 characters *)
id_start     = "a".."z" | "0".."9" ;
sep          = " " | "," ;
```

Example: `backend-rules @data svc-inventory`. A bare id designates a file, `@id` a redirect. The two namespaces are distinct.

v2 is a superset of v1 apart from two additions (separator, `@`): the v1 sequence `A124a8B98Zj8` is written `a-up @124 a-low @8 b-up @98 zj @8` once the ids are lowercased. This example and the one of §6.1 of v1 are part of the tests.

Anything outside the grammar is an `INVALID_SEQUENCE` error: uppercase letters, paths, references stuck together (`a@b`), an empty sequence, a sequence of more than 2,000 characters. Nothing is guessed or corrected.

### 2.3 Manifest

A single `dcr.json` file at the root of the base:

```json
{
  "schema_version": 2,
  "files": {
    "backend-rules": { "path": "docs/architecture/backend-rules.md", "description": "Mandatory architecture rules" }
  },
  "redirects": {
    "core": { "sequence": "backend-rules api-conventions", "description": "Required baseline for any backend change" }
  },
  "limits": { "max_files": 64 }
}
```

- `description` is mandatory, on one line, 200 characters at most. "One line" excludes any character that ends one, including the Unicode separators (U+0085, U+2028, U+2029). The other control characters are refused too (Escape, backspace, U+0000 to U+001F, U+007F to U+009F): displayed with the catalog, they would drive the terminal. Only the tab is allowed.
- `path` is relative to the root, with `/`. These are refused: an absolute path, a drive letter, `..`, a backslash, a control character (tab, line break, Unicode line separator), and any link (symbolic link or junction) that leads outside the root. Whatever could leave the root gets the code `PATH_OUTSIDE_ROOT`; a control character, which does not leave it, gets `INVALID_MANIFEST`. A path must designate a regular file: a folder, a named pipe or a device give an `IO_ERROR`, never a wait.
- Unknown keys, duplicate keys and non-conforming ids are errors: a typo does not go unnoticed. In a message, a key or a group name is shown on one line: whatever is not text (line break, control character) becomes U+FFFD there.
- Half of a surrogate pair written alone (an escape from `\ud800` to `\udfff` without its counterpart) is refused: no answer could carry it in UTF-8.
- `groups` (optional) associates a one-line description with a group, that is, with a folder of documents (§2.8). A name that matches no folder does not prevent the base from working: `validate` reports it with a warning.
- `sources` (optional) lists the folders that `dcr sync` scans to find new documents; `dcr init` writes it. When there is only one, it is also the origin of group names (§2.8).

### 2.4 Resolution

1. The sequence is read from left to right; a redirect is expanded at its position, depth first.
2. A file appears only once; its first occurrence sets its position.
3. `exclude` (optional) is a sequence: the files it reaches are removed from the result and listed as omitted. They are not even read.
4. The remaining files are read once each, then assembled.
5. All or nothing: the slightest error cancels the resolution. No partial context is returned.

Transport normalization, and nothing else: strict UTF-8, BOM removed, line endings as LF, one final line break. The text itself is never modified.

A single measure of size applies everywhere: that of what `resolve` returns, that is, the normalized text of each file plus its two delimiters. `validate`, `plan`, `init` and `sync` all use it. A base declared valid therefore contains neither a document nor a redirect that `resolve` would refuse for its size, and neither `init` nor `sync` indexes a document that could never be returned.

### 2.5 Output

For the model (MCP, or the CLI without option):

```text
dcr ok | 2 files | ~820 tok | 1885 bytes | hash a1dfdb44c414
[dcr:a1dfdb44 file=backend-rules]
…raw content…
[/dcr:a1dfdb44]
[dcr:a1dfdb44 file=api-conventions]
…raw content…
[/dcr:a1dfdb44]
```

For a program (`--json`): `status`, `input_sequence`, `exclude`, `resolved_files` (id, bytes, sha256, estimated tokens), `omitted_files`, `resolved_redirects`, `context`, `boundary`, `content_hash`, `statistics`.

Errors, in a stable format: `{"status": "error", "errors": [{"code", "message", "resource_id"?, "suggestions"?, "details"?}]}`.

Codes: `INVALID_SEQUENCE`, `UNKNOWN_FILE`, `UNKNOWN_REDIRECT`, `UNKNOWN_GROUP`, `CIRCULAR_REDIRECT`, `MAX_DEPTH_EXCEEDED`, `MAX_EXPANSIONS_EXCEEDED`, `MAX_FILES_EXCEEDED`, `MAX_FILE_SIZE_EXCEEDED`, `MAX_CONTEXT_SIZE_EXCEEDED`, `INVALID_MANIFEST`, `INVALID_RESOURCE`, `PATH_OUTSIDE_ROOT`, `IO_ERROR`, `INDEX_OUT_OF_DATE`. The last one comes only from `sync --check`, when the index is sound but the documents have changed. A `"status": "error"` answer always contains at least one error. No message contains an absolute path.

### 2.6 Default limits

| Limit | Default | Role |
|---|---|---|
| `max_sequence_chars` | 2,000 | Length of a sequence |
| `max_depth` | 16 | Levels of nested redirects |
| `max_expansions` | 1,000 | References visited per resolution |
| `max_files` | 64 | Files loaded per resolution |
| `max_file_bytes` | 131,072 | Size of one file |
| `max_context_bytes` | 48,000 | Size of any answer, assembled context or catalog (≈ 21,000 tokens) |
| `max_flat_catalog_bytes` | 12,000 | Size up to which `catalog` returns the whole catalog at once |

Each one is set in `limits` of the manifest, and then applies everywhere: to the sequences of redirects as to those of requests, to `sync` as to `resolve`. Exceeding one of the first six is an error, never a truncation; the size error details the bytes per file so that the agent can split its request, or names the document that exceeds the limit on its own, since splitting would change nothing. The last one is not a safety limit but a presentation threshold.

### 2.7 Interfaces

| Command | MCP | CLI | Use |
|---|---|---|---|
| `catalog` | yes | yes | Know what exists (§2.8) |
| `resolve` | yes | yes | Load the content |
| `plan` | no | yes | See what a sequence would load and the exact size of the answer, without content |
| `validate` | no | yes | Check the whole base (CI, author) |
| `init` | no | yes | Create the index of a project from its documents and declare the server for Claude Code |
| `sync` | no | yes | Add the documents that appeared, remove those that disappeared, follow those renamed and moved, without touching manual work. A document is removed only if its absence is observed: one in a folder that the system refuses to read keeps its entry, and `sync --check` then fails rather than answering "up to date". It fails likewise when a new document could not be read. A `dcr.json` that is a symbolic link is neither replaced nor followed; a `dcr.json` that has a second name on disk (hard link) is not replaced either. A moved document is held to the rules of a new one (readable, of permitted size, path distinct from the others regardless of case); a move recognized by the file name alone is reported as such; the id of a removed document that a redirect names is not reassigned in the same pass |

The MCP server (stdio, standard library only) is only a shell: it calls the same functions as the CLI, and a test checks that both return the same text byte for byte. Each of its answers fits on one line, like each record of the `DCR_LOG` log: the three line breaks that JSON leaves as they are (U+0085, U+2028, U+2029) are written there as escapes, without changing the value read. A received line that Python cannot read — invalid JSON, brackets nested too deeply, a number of several thousand digits — gets an error and the session goes on. The server finds the project on its own, walking up from the current folder to the first `dcr.json`, then, failing that, in the project opened by Claude Code (`CLAUDE_PROJECT_DIR`): the nearest project comes before the one the client opened. In a project without an index it offers no tool, which allows it to be declared once for every project; in an indexed project, it tells Claude to consult the catalog before searching the files.

### 2.8 Catalog

`catalog` has three forms:

| Call | Answer |
|---|---|
| no argument, small base | The whole catalog: every document (id, estimated size, description), then the redirects |
| no argument, large base | Overview: the redirects with their description, then only the ids of the documents, sorted by group |
| `groups` = group names | The documents of these groups, with description and size |

`groups = "*"` forces the full catalog. The switch between the first two forms happens at the `max_flat_catalog_bytes` threshold.

None of these forms exceeds `max_context_bytes`. A full catalog or a group detail that is too large is refused, with what to ask for instead and the bytes per group. The overview, for its part, first drops the ids to keep only the groups, their counts and their descriptions; it is refused only if that is not enough.

A group is the folder of the document, relative to the source folder when the manifest declares only one (`services`, `ops/runbooks`), to the project root otherwise (`docs/services`). It is derived, so nothing has to be declared or kept up to date. Its name depends only on the location of the document and on `sources`, never on the other documents: the first version computed it from the folder common to all documents, so that a single file added elsewhere renamed every group. An unknown group is an `UNKNOWN_GROUP` error. The manifest can give a group a one-line description, shown in the overview: in real sessions, it was enough to get a useful document loaded that had been forgotten until then, without preventing the wrong choice of a document with an ambiguous id.

Why a threshold rather than a systematic overview: on a small base, the overview costs a round trip for almost nothing.

Why 12,000 bytes: on a catalog of 20,640 bytes, the overview proved roughly neutral in a client with a heavy base context (13% less context, 1.5 more requests) and 27% cheaper in real sessions in a light client, at the price of one fact missed out of sixty. Its known weakness: choosing on the id alone sometimes loads an off-topic document, or forgets a useful one.

### 2.9 Architecture

| Module | Role |
|---|---|
| `dcr/notation.py` | Lexer and parser of the sequence |
| `dcr/manifest.py` | Reading and validation of `dcr.json`, path confinement |
| `dcr/resolver.py` | Expansion, deduplication, cycles, limits, reading, assembly |
| `dcr/validator.py` | Check of the whole base |
| `dcr/api.py` | Shared operations, text and JSON rendering, measurement log |
| `dcr/project.py` | Project setup: `init`, `sync`, declaration of the server |
| `dcr/__main__.py` | CLI, project discovery |
| `dcr/mcp_server.py` | MCP adapter |

Python 3, no dependency. Only one command calls an external program: `sync` queries git, when present, with two read-only commands, to recognize a renamed file by the content git kept of the old one. Without git, a rename is treated as a removal and an addition. The "loader", the "assembler" and the "cache" of v1 have no module of their own: the first two fit in one function each, the third is removed (D7).

---

## 3. Answers to the questions of §17 of v1

1. **Compact or readable notation?** Readable only. The compact one is ambiguous (D2) and saves nothing measurable.
2. **Named aliases?** Yes: every redirect is named. A numeric name remains allowed (`@124`).
3. **Groups, placeholders?** No. No need appeared in the experiment.
4. **Concurrent updates?** The manifest and each file are read once per resolution, without a lock. A simultaneous write can give a mix of versions across files; the hash returned describes exactly what was served. On Windows, the system refuses for an instant to open a file that another program is replacing: the read of `dcr.json` and of the documents is then retried for less than a tenth of a second before failing with `IO_ERROR`. Sufficient for a single-user prototype.
5. **Session tracking?** No state on the server side. `exclude`, declared by the model, is the only mechanism compatible with a conversation that can be compacted at any time.
6. **Measuring the tokens saved?** Through the provider's usage counters, read request by request in the transcripts (`experiment/collect.py`). The bytes → tokens estimate is only indicative; it was calibrated on these same readings.
7. **Exposing the context without inflating the answer?** Plain text, one header line, only two tools (D5, D12).

---

## 4. What v2 does not do

- **A catalog beyond a few thousand documents.** The overview still costs about 11 tokens per document (3,339 tokens measured for 295 entries) and would reach the tool caps around 1,100 entries through a terminal, 2,200 through MCP (extrapolation). Beyond `max_context_bytes`, the overview already lists only the groups and their counts; a group of several hundred documents, however, can no longer be detailed in one answer. One more level would then be needed.
- **Addressing a section** (`document#section`). This is probably the most direct lever on content tokens, but it forces the engine to interpret Markdown. To be evaluated on a corpus with long documents.
- **Exclusion conditioned by a hash.** `exclude` trusts the model: if a document has changed since it was loaded, it will not be sent again.
- **Source code.** DCR serves documentation chosen by a human. For a coding task, the agent will still have to read the source files.
