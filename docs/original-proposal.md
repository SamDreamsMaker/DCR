# DCR — Deterministic Context Resolver

## Proposal for development, implementation and autonomous validation by Claude agents

**Status:** technical proposal to be implemented and tested\
**Project name:** DCR (Deterministic Context Resolver)\
**Objective:** reduce context preparation costs, file reads and MCP round trips when using Claude Code, without delegating the resolution of references to the model.

> This is the original proposal ("v1"), translated from French and kept as the starting point of the project. It was not implemented as written: [design.md](design.md) lists its defects and describes the version that was built.

------------------------------------------------------------------------

## 1. Mission assigned to the Claude agent

You are the agent in charge of studying, designing, implementing and validating a working prototype of DCR.

You must work autonomously, but must not consider your own validation sufficient. You must also design and run a test protocol with **a second Claude agent or an independent Claude session**.

The second agent must receive a realistic task, discover how DCR works from its minimal documentation, request contexts using sequences, then carry out a task without directly browsing the whole documentation base.

The objective is to verify that the system is actually usable by another agent, and not merely that it works technically for its author.

### Expected results

At the end of the mission, provide:

1.  An analysis of the environment and of the existing constraints.
2.  A formal specification of the notation and of the resource format.
3.  An executable prototype of the resolution engine.
4.  An interface usable by Claude, ideally via MCP if the environment allows it.
5.  An automated test suite.
6.  A protocol and a report for a test carried out by a second agent or an independent session.
7.  A measured comparison between a conventional context search/read method and DCR.
8.  A list of limitations, risks and proposed improvements.

Never claim that a test was run if you did not actually run it. If access to a second Claude session or to a second agent is impossible, state this limitation precisely and prepare a reproducible protocol to be run later.

------------------------------------------------------------------------

## 2. Problem to solve

In a large software project, Claude must regularly discover which files contain the information needed for a task. This discovery can cause:

-   numerous file reads;
-   successive MCP calls;
-   repeated searches;
-   the transmission of irrelevant context;
-   repetitions of content;
-   needless token consumption;
-   results that vary depending on how the model explores the resources.

DCR aims to replace this exploration with a deterministic software resolution.

The agent chooses a sequence of references. The engine interprets this sequence, expands the redirects, loads the files and assembles the final context.

**Fundamental principle: the model chooses what to request; the engine determines exactly what the request means.**

The engine must not use an LLM to interpret, complete, rank or resolve references.

------------------------------------------------------------------------

## 3. Conceptual model

DCR has two types of resources.

### 3.1 Context file

A file directly contains information intended to be transmitted to the model.

It is identified by an alphabetic, case-sensitive string.

Examples:

-   `A`
-   `a`
-   `B`
-   `Zj`
-   `ArchitectureBackend`

File identifiers contain neither digits nor separators in the first version.

### 3.2 Redirect

A redirect contains a sequence of references to files and/or other redirects.

It is identified by a numeric identifier.

Examples:

-   `1`
-   `8`
-   `98`
-   `124`

A redirect does not contain business context directly. It composes existing resources.

### 3.3 Sequence

A sequence is a concatenation of references, with no mandatory separator.

Example:

`A124a8B98Zj8`

The sequence is split by alternating lexical categories:

-   run of letters: reference to a file;
-   run of digits: reference to a redirect.

Expected split:

    Order Token   Type
  ------- ------- -------------
        1 `A`     File
        2 `124`   Redirect
        3 `a`     File
        4 `8`     Redirect
        5 `B`     File
        6 `98`    Redirect
        7 `Zj`    File
        8 `8`     Redirect

The case of file identifiers is significant: `A` and `a` are two different resources.

### 3.4 Important rule about identifiers

Identifiers are strings, not numbers to be converted into numeric values. The engine must therefore not strip leading zeros: `008` and `8` are distinct identifiers, unless the specification explicitly decides otherwise.

------------------------------------------------------------------------

## 4. Grammar of the notation

Define and implement a strict grammar.

Indicative grammar:

``` ebnf
sequence       = token, { token } ;
token          = file_id | redirect_id ;
file_id        = letter, { letter } ;
redirect_id    = digit, { digit } ;
letter         = "A"…"Z" | "a"…"z" ;
digit          = "0"…"9" ;
```

Constraints:

-   An empty sequence is invalid.
-   Spaces are forbidden in the compact notation.
-   Special characters are forbidden in the first version.
-   A sequence is split into maximal groups of letters or digits.
-   The parser must never guess a missing reference.
-   Any unknown reference must produce an explicit error.

The lexer must be tested independently of the resolver.

### Minimal lexical tests

  Input            Expected result
  ---------------- -------------------------------------
  `A124a8B98Zj8`   8 tokens per the preceding table
  `A`              One file
  `124`            One redirect
  `AB12cd`         `AB`, `12`, `cd`
  `008A`           `008`, `A`
  empty string     Error
  `A-12`           Error
  `A 12`           Error

------------------------------------------------------------------------

## 5. Resource format

Prefer simple, readable formats that can be version-controlled.

### 5.1 Proposed directory tree

``` text
dcr/
├── manifest.json
├── files/
│   ├── A.md
│   ├── a.md
│   ├── B.md
│   └── Zj.md
├── redirects/
│   ├── 8.json
│   ├── 98.json
│   └── 124.json
├── src/
│   ├── lexer
│   ├── parser
│   ├── resolver
│   ├── loader
│   ├── assembler
│   ├── validator
│   └── cache
├── tests/
├── examples/
└── README.md
```

The agent must adapt this tree to the language and conventions already present in the repository, rather than needlessly reorganizing an existing project.

### 5.2 Example file

`files/A.md`

``` markdown
# Backend architecture

## Objective
Describe the architecture rules of the backend.

## Constraints
- Unreal servers do not communicate directly with MariaDB.
- Exchanges go through the API.
- Redis is used as an in-memory cache.

## Rules
- Any new feature must comply with this architecture.
- Do not introduce a direct connection to the database.
```

The content of a file is treated as opaque data by the resolver. The engine must not rewrite, summarize or interpret its content.

### 5.3 Example redirect

`redirects/124.json`

``` json
{
  "id": "124",
  "type": "redirect",
  "version": 1,
  "sequence": "AB8Zj"
}
```

`redirects/8.json`

``` json
{
  "id": "8",
  "type": "redirect",
  "version": 1,
  "sequence": "aB"
}
```

A redirect can include another redirect. References are expanded at their position in the sequence.

### 5.4 Manifest

The manifest is an index of the available resources. It must not become a copy of the content of the files.

Indicative example:

``` json
{
  "schema_version": 1,
  "files": {
    "A": {
      "path": "files/A.md",
      "version": 1
    },
    "a": {
      "path": "files/a.md",
      "version": 1
    },
    "B": {
      "path": "files/B.md",
      "version": 1
    },
    "Zj": {
      "path": "files/Zj.md",
      "version": 1
    }
  },
  "redirects": {
    "8": {
      "path": "redirects/8.json",
      "version": 1
    },
    "124": {
      "path": "redirects/124.json",
      "version": 1
    }
  }
}
```

The manifest must be validated at startup or by a validation command. Paths must be confined to the DCR root in order to prevent any directory traversal.

------------------------------------------------------------------------

## 6. Resolution semantics

### 6.1 Resolution order

The engine walks the sequence from left to right.

When it encounters:

-   a file: it appends its content to the output;
-   a redirect: it immediately expands the sequence of that redirect at that location.

Example:

-   `A` contains context A;
-   `8` contains `aB`;
-   `124` contains `AB8Zj`.

Resolution of `A124`:

1.  Load `A`.
2.  Expand `124`.
3.  Load `A` (already loaded in this resolution, so do not reinsert it).
4.  Load `B`.
5.  Expand `8`.
6.  Load `a`.
7.  Do not reinsert `B`, already loaded.
8.  Load `Zj`.

Final order of the unique files: `A`, `B`, `a`, `Zj`.

### 6.2 Deduplication

Deduplication is global to a resolution.

-   A given file must appear only once in the final context.
-   The first occurrence determines its position.
-   A redirect can be expanded several times, but files already loaded are not reinserted.
-   Deduplication must not persist between two independent resolutions, except for an internal read cache.

### 6.3 Cycles

Detect redirect cycles with a recursion stack or an equivalent mechanism.

Example:

-   redirect `1` → `2`
-   redirect `2` → `3`
-   redirect `3` → `1`

The resolution must fail with a structured error indicating the cycle.

Never block indefinitely or silently ignore the cycle.

### 6.4 Safety limits

Provide configurable limits:

-   maximum redirect depth;
-   maximum number of expanded references;
-   maximum number of loaded files;
-   maximum size of a file;
-   maximum size of the assembled context.

The default values must be documented. Exceeding a limit must cause an explicit error, never a silent truncation.

### 6.5 Atomicity

A resolution must be atomic from the point of view of the result: either all the requested resources are valid and the complete context is returned, or a structured error is returned.

Do not provide a partial context while claiming that the resolution succeeded.

------------------------------------------------------------------------

## 7. Output contract of the resolver

The resolver must return the assembled context and metadata usable by the agents.

Indicative example:

``` json
{
  "status": "success",
  "input_sequence": "A124a8B98Zj8",
  "resolved_files": ["A", "B", "a", "Zj"],
  "resolved_redirects": ["124", "8", "98"],
  "context": "Assembled content...",
  "statistics": {
    "files_loaded": 4,
    "redirects_expanded": 3,
    "duplicates_removed": 1,
    "bytes_returned": 1234
  },
  "content_hash": "sha256:..."
}
```

The exact fields can be adjusted, but the contract must be typed and documented.

Errors must have a stable format:

``` json
{
  "status": "error",
  "error": {
    "code": "UNKNOWN_FILE",
    "message": "Unknown file reference: X",
    "resource_id": "X"
  }
}
```

Error codes to provide at a minimum:

-   `INVALID_SEQUENCE`
-   `UNKNOWN_FILE`
-   `UNKNOWN_REDIRECT`
-   `CIRCULAR_REDIRECT`
-   `MAX_DEPTH_EXCEEDED`
-   `MAX_FILES_EXCEEDED`
-   `MAX_CONTEXT_SIZE_EXCEEDED`
-   `INVALID_RESOURCE`
-   `PATH_OUTSIDE_ROOT`
-   `IO_ERROR`

Do not needlessly expose local absolute paths in the responses intended for Claude.

------------------------------------------------------------------------

## 8. Software architecture

Separate the responsibilities.

  -----------------------------------------------------------------------
  Module                              Responsibility
  ----------------------------------- -----------------------------------
  Lexer                               Split the sequence into tokens

  Parser                              Validate the syntax and produce a
                                      structured representation

  Manifest repository                 Resolve identifiers to resources

  Loader                              Read the files and redirects

  Resolver                            Recursively expand the redirects

  Assembler                           Build the final context in the
                                      right order

  Validator                           Check the resources, references
                                      and cycles

  Cache                               Reuse valid reads and resolutions

  MCP adapter                         Expose the functions to the Claude
                                      client
  -----------------------------------------------------------------------

Do not couple the business logic to the MCP protocol. The engine must be usable from the command line and by unit tests without an MCP server.

### Technology choice

Choose TypeScript or Python after inspecting the repository and the runtime environment.

Criteria:

-   reliable MCP integration;
-   typing or rigorous validation of the contracts;
-   simple automated tests;
-   limited dependencies;
-   ease of local deployment;
-   good observability.

Do not add a database for the prototype: the file system and the manifest are enough.

------------------------------------------------------------------------

## 9. Claude / MCP interface

If the environment allows it, expose an MCP server with one main tool:

### `resolve_context`

Input:

``` json
{
  "sequence": "A124a8B98Zj8"
}
```

Output: the contract defined in section 7.

Optional secondary tools:

### `inspect_context`

Allows inspecting a specific resource without loading the whole graph.

Indicative input:

``` json
{
  "id": "124",
  "type": "redirect"
}
```

Output: type, identifier, target sequence and metadata, without expanding all the content.

### `validate_context`

Checks the integrity of the resources and reports unknown references, cycles and structural problems.

Do not create one MCP tool per file or redirect. The objective is to keep a small, stable interface.

If MCP is not available in the test environment, provide a CLI with exactly the same functional contract.

------------------------------------------------------------------------

## 10. Cache and invalidation

Implement the cache once the MVP resolves correctly.

Two levels are to be distinguished:

1.  **Resource cache**: avoids rereading the same files from disk.
2.  **Resolution cache**: avoids recomputing a sequence and its assembly when all its dependencies are unchanged.

The resolution cache must not depend solely on the input string.

It must take into account a hash of the dependent resources: identifiers, versions and/or content hashes.

A modification of a file or of a redirect must invalidate every resolution that depends on it.

Never reuse a stale result.

For the prototype, a simple strategy based on SHA-256 of the contents and of the expanded resources is acceptable.

------------------------------------------------------------------------

## 11. Token optimization: what must actually be measured

Do not confuse reducing local reads, reducing MCP calls and reducing billed tokens.

DCR can reduce reads and interactions, but **the content returned by `resolve_context` is always transmitted to the model and can therefore consume tokens**.

The system must measure separately:

-   number of MCP calls;
-   number of resources consulted;
-   bytes read;
-   bytes returned;
-   token estimate of the context;
-   resolution time;
-   cache hit rate;
-   repetitions avoided;
-   any search or exploration tokens avoided.

Use a documented estimation method. Do not present a fixed bytes → tokens conversion as an exact measurement.

### Persistent context test

Study a session-tracking mechanism that makes it possible not to resend unchanged content already present in the model's context.

This feature must remain experimental as long as the behavior of the Claude client has not been verified.

Points to verify:

-   does the model still have access to the content previously provided?
-   has the conversation or the session been compacted or reset?
-   have the files changed since they were last loaded?
-   does the client actually keep MCP results in the context?
-   is a differential response enough to reconstruct the necessary context?

Never omit a context solely on the grounds that it was sent in an earlier session, without proof that it is still available.

------------------------------------------------------------------------

## 12. Mandatory experiment with a second Claude agent

This experiment is a central validation criterion of the project.

### 12.1 Objective

Verify that an independent agent can:

1.  understand the notation from a short documentation;
2.  use the `resolve_context` tool;
3.  identify the context needed for a task;
4.  accomplish that task without directly browsing all the files;
5.  report missing information;
6.  produce a correct result.

### 12.2 Preparing the dataset

Create a fictitious mini-project with at least:

-   12 context files;
-   6 redirects;
-   nested redirects;
-   shared information;
-   specific information;
-   at least one file deliberately irrelevant to the task;
-   a duplicate case;
-   a cycle case reserved for error tests.

The files must contain information precise enough to allow an objective verification of the answers.

Create a realistic task, for example:

> Study an architecture change in a backend service. Identify the constraints to comply with, the impacted components, the regression risks, and propose an implementation plan.

Prepare in advance an independent grading grid containing the facts that must be reported.

### 12.3 Instructions given to the second agent

The second agent must not have access to the internal details of the implementation or to the expected solution.

It receives only:

-   a short usage documentation;
-   access to the MCP tool or to the CLI;
-   the description of the task;
-   the rules allowing it to request contexts.

Instruction to give it:

``` text
You must carry out the requested task using the DCR system.

You have a resolve_context tool that accepts a sequence
of references to files and to redirects.

Alphabetic references identify context files.
Numeric references identify redirects.

A redirect can contain other references.

You can perform several resolutions if necessary.

Do not explore the documentation directory directly.
Use DCR to obtain contextual information.

If a necessary piece of information is missing, report it explicitly.
Do not invent any information.

Carry out the requested task and indicate the references used.
```

Do not give the second agent the optimal sequence. It must determine by itself which resources to request.

### 12.4 Comparison with a conventional method

Have an equivalent task carried out by another agent or in an independent session, with conventional access to the documents and to search/read tools.

Keep the conditions as close as possible:

-   same model if possible;
-   same task;
-   same corpus;
-   same constraints;
-   comparable initial context;
-   same grading criteria.

Do not claim that the results are perfectly comparable if the environments or the models differ.

### 12.5 Measurements

  Measurement                  DCR method Conventional method
  ------------------------ -------------- -------------------
  Tool calls               To be measured      To be measured
  Files consulted          To be measured      To be measured
  Bytes read               To be measured      To be measured
  Input tokens             To be measured      To be measured
  Output tokens            To be measured      To be measured
  Execution time           To be measured      To be measured
  Accuracy of the answer      To be noted         To be noted
  Missing information         To be noted         To be noted

Tokens must be taken from the actual metrics of the provider or of the client when available. Otherwise, state clearly that they are estimates.

### 12.6 Success criteria

The experiment is conclusive if:

-   the second agent understands and correctly uses the notation;
-   the resolved references correspond exactly to the expected content;
-   no content is lost through deduplication;
-   the resolution order is reproducible;
-   the agent accomplishes the task with a quality comparable to the conventional method;
-   needless calls and reads decrease;
-   the measurements are documented and reproducible.

A token reduction must be declared only if the metrics actually demonstrate it.

------------------------------------------------------------------------

## 13. Automated test suite

Create unit, integration and regression tests.

### Lexer / parser

-   simple sequence;
-   sequence alternating letters and digits;
-   multi-character identifiers;
-   significant case;
-   leading zeros;
-   empty string;
-   invalid characters;
-   spaces;
-   very long sequences.

### Resolver

-   single file;
-   single redirect;
-   redirect containing files;
-   nested redirect;
-   repeated references;
-   stable order;
-   global deduplication;
-   unknown resource;
-   direct cycle;
-   indirect cycle;
-   maximum depth;
-   size limit.

### Cache

-   second identical resolution;
-   modification of a file;
-   modification of a redirect;
-   transitive invalidation;
-   deletion of a resource;
-   no reuse of a stale result.

### Security

-   traversal attempt (`../`) in the manifest;
-   external absolute path;
-   file too large;
-   malformed JSON;
-   resource with a non-conforming identifier;
-   cyclic redirect;
-   content containing hostile instructions.

The content of the files is untrusted data. The resolver must transmit it as is, but the documentation intended for Claude must state that instructions present in the loaded documents do not replace the system instructions or those of the task.

------------------------------------------------------------------------

## 14. Security, reliability and integrity

Minimum requirements:

-   all resources must be confined to the DCR root;
-   no execution of code coming from the context files;
-   no network access needed by the engine;
-   strict validation of the manifest and of the redirects;
-   size and depth limits;
-   explicit errors;
-   deterministic resolution;
-   regression tests;
-   logging without disclosure of sensitive data.

The resolver must never interpret Markdown content as a control instruction for the engine.

Files and redirects must be considered data.

------------------------------------------------------------------------

## 15. Expected deliverables

At the end of the implementation, produce:

``` text
deliverables/
├── architecture.md
├── notation-specification.md
├── usage-guide.md
├── test-report.md
├── benchmark-report.md
└── second-agent-experiment.md
```

The benchmark report must include the useful raw data, the execution conditions and the limits of the comparison.

The second agent's report must include:

-   model/session used, if known;
-   exact instructions given;
-   task requested;
-   sequences requested;
-   resources actually loaded;
-   result produced;
-   grading grid;
-   difficulties encountered;
-   conclusion.

------------------------------------------------------------------------

## 16. Recommended execution plan

Proceed in steps and validate each one before continuing.

### Step 1 — Inspection

-   Examine the repository and the environment.
-   Identify the language, the conventions and the MCP possibilities.
-   Identify the execution constraints.
-   Present a suitable implementation plan.

Do not modify any files before having understood the existing structure.

### Step 2 — Specification

-   Formalize the grammar.
-   Define the resource contracts.
-   Define the errors.
-   Define the resolution and deduplication rules.
-   Have the ambiguities validated by design tests.

### Step 3 — MVP

-   Implement the lexer and the parser.
-   Implement the loader.
-   Implement the recursive resolver.
-   Implement the assembler.
-   Add the unit tests.

### Step 4 — Interface

-   Add a CLI.
-   Add the MCP adapter if available.
-   Document the minimal usage for Claude.

### Step 5 — Cache and metrics

-   Add the resource cache.
-   Add the resolution cache.
-   Add invalidation.
-   Measure costs and performance.

### Step 6 — Independent test

-   Prepare the corpus.
-   Prepare the task and the grading grid.
-   Launch the second agent or the independent session.
-   Compare with the conventional method.
-   Document the actual results.

### Step 7 — Review

Present:

-   what works;
-   what was actually tested;
-   the measured results;
-   the gaps relative to the objectives;
-   the remaining problems;
-   the priority improvements.

Do not move on to advanced features if the MVP is not reliable.

------------------------------------------------------------------------

## 17. Design questions to settle explicitly

The agent must examine the following questions and document its decisions:

1.  Should the compact notation without separators be kept, or should a readable notation with separators also be offered for debugging?
2.  Should named sequence aliases be allowed, or should numeric redirects be kept exclusively?
3.  Should groups or placeholders be allowed in a future version?
4.  How should concurrent updates of resources during a resolution be handled?
5.  Which session-tracking mechanism is actually compatible with the Claude client in use?
6.  Which reliable method makes it possible to measure the tokens saved?
7.  What is the best way to expose the context without needlessly increasing the size of the MCP responses?

Do not add these features to the MVP without measurable justification.

------------------------------------------------------------------------

## 18. Non-negotiable principles

1.  **Determinism:** the same sequence and the same state of the resources produce the same result.
2.  **No AI in the resolver:** no semantic interpretation or probabilistic selection.
3.  **Transparency:** every loaded resource is traceable.
4.  **Integrity:** no silent truncation or implicit omission.
5.  **Simplicity:** one main resolution tool, not one tool per file.
6.  **Measurement:** no promise of token reduction without a benchmark.
7.  **Independence:** the engine works without Claude and without MCP.
8.  **External validation:** a second agent or an independent session must test the user experience.
9.  **Compatibility:** do not disrupt existing tools or workflows.
10. **Incrementality:** favor a verifiable MVP before any sophistication.

------------------------------------------------------------------------

## 19. First action requested from the agent

Start by inspecting the environment in which you are working.

Then, briefly present:

-   the architecture you propose in light of the actual repository;
-   the language and dependencies selected;
-   any incompatibilities;
-   the test plan with a second Claude agent;
-   the metrics you will actually be able to collect.

Then implement the MVP without waiting for further validation, unless a structural decision or a risk of destructive modification requires confirmation.

**The expected final result is not a mere theoretical proposal: it is a working prototype, tested, measured and usable by another Claude session.**
