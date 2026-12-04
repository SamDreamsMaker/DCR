"""What Linux and macOS allow and Windows does not: names, special files, rights.

Found by running real commands under Linux. Each test failed before its fix. Where the
system accepts the name or the file, the test uses the real thing; elsewhere the listing
is simulated, or the test is skipped.
"""

import contextlib
import errno
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dcr import __main__ as cli
from dcr import __version__, api, project
from dcr import errors as E
from dcr.errors import DcrError
from dcr.manifest import load_manifest
from dcr.mcp_server import serve

from .support import RootCase, clean_env
from .test_project import ProjectCase

HALF = chr(0xD83C)  # the first half of a character pair, alone
NOT_UTF8 = chr(0xDCE9)  # how Python keeps, in a file name, a byte that is not UTF-8
MARK = chr(0xFFFD)  # what is shown in their place
ESCAPED_HALF = chr(92) + "ud83c"  # the same half as JSON writes it
ESCAPED_PAIR = ESCAPED_HALF + chr(92) + "udf89"


def codes(outcome) -> list[str]:
    return [error["code"] for error in outcome.data["errors"]]


def run(*args: str, cwd) -> subprocess.CompletedProcess:
    """A real process with a time limit: a command that waits forever fails the test instead of blocking it."""
    return subprocess.run([sys.executable, "-m", "dcr", *args], cwd=cwd, env=clean_env(), capture_output=True, timeout=60)


class OddNames(ProjectCase):
    """One file with a name the index cannot hold made `init` fail, with a traceback or as a whole."""

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")

    def beside(self, *names: str) -> bool:
        """Documents next to docs/a.md: real files where the system takes the names, a simulated listing elsewhere."""
        try:
            for name in names:
                (self.root / "docs" / name).write_text("# Odd\n", encoding="utf-8")
            return True
        except (OSError, ValueError):
            listing = (sorted(["docs/a.md", *(f"docs/{name}" for name in names)]), [], [])
            patcher = mock.patch("dcr.project.find_documents", return_value=listing)
            patcher.start()
            self.addCleanup(patcher.stop)
            return False

    def test_a_name_that_is_not_utf8_is_set_aside(self):
        real = self.beside("caf" + NOT_UTF8 + ".md")
        aside = [{"path": f"docs/caf{MARK}.md", "reason": "its name is not valid UTF-8"}]
        outcome = api.init_project(self.root, mcp=False)
        self.assertEqual((outcome.data["indexed"], outcome.data["skipped"]), (1, aside))
        outcome.text.encode("utf-8")  # the report can be written
        synced = api.sync_project(self.root)
        self.assertEqual((synced.data["added"], synced.data["skipped"], synced.data["in_sync"]), ([], aside, True))
        self.assertTrue(api.validate_base(self.root).ok)
        if real:
            done = run("sync", "--json", cwd=self.root)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(json.loads(done.stdout.decode("utf-8"))["skipped"], aside)

    def test_a_folder_whose_name_is_not_utf8(self):
        odd = "caf" + NOT_UTF8
        try:
            (self.root / odd / "build").mkdir(parents=True)
            (self.root / odd / "note.md").write_text("# Note\n", encoding="utf-8")
        except (OSError, ValueError):
            self.skipTest("this system refuses a name that is not UTF-8")
        named = api.init_project(self.root, [odd], mcp=False)
        self.assertEqual(codes(named), [E.INVALID_RESOURCE])
        self.assertIn(f"source folder 'caf{MARK}' cannot be indexed: its name is not valid UTF-8", named.text)
        self.assertFalse((self.root / "dcr.json").exists())
        whole = api.init_project(self.root, ["."], mcp=False)
        self.assertEqual((whole.data["indexed"], whole.data["ignored_folders"]), (1, [f"caf{MARK}/build"]))
        self.assertEqual([item["path"] for item in whole.data["skipped"]], [f"caf{MARK}/note.md"])
        whole.text.encode("utf-8")

    def test_a_name_with_a_control_character_is_set_aside_on_one_line(self):
        self.beside("tab\there.md", "new\nline.md")
        reason = "its name contains a control character (a tab, a line break...)"
        aside = [{"path": f"docs/new{MARK}line.md", "reason": reason}, {"path": f"docs/tab{MARK}here.md", "reason": reason}]
        outcome = api.init_project(self.root, mcp=False)
        self.assertEqual((outcome.data["indexed"], outcome.data["skipped"]), (1, aside))
        self.assertEqual(len([line for line in outcome.text.splitlines() if line.startswith("  skipped ")]), 2)
        self.assertNotIn("\t", outcome.text)
        synced = api.sync_project(self.root)
        self.assertEqual((synced.data["in_sync"], synced.data["skipped"]), (True, aside))

    @unittest.skipUnless(os.name == "posix", "Windows cannot hold these names")
    def test_a_colon_and_a_backslash_for_real(self):
        self.doc("docs/b:c.md", "# Colon\n")
        self.doc("docs/d\\e.md", "# Backslash\n")
        reason = "its name contains ':' or a backslash, which a path of the index cannot hold"
        report = project.init(self.root, mcp=False)
        self.assertEqual(report["indexed"], 1)
        self.assertEqual(report["skipped"], [{"path": "docs/b:c.md", "reason": reason}, {"path": "docs/d\\e.md", "reason": reason}])
        self.assertTrue(api.validate_base(self.root).ok)

    def test_a_description_taken_from_the_name_is_one_line_and_never_empty(self):
        self.assertEqual(project.describe("```\n", "odd\nname"), "odd name")
        self.assertEqual(project.describe("```\n", " "), "document")

    def test_a_path_with_a_control_character_is_refused_in_a_manifest(self):
        document = {"schema_version": 2, "files": {"a": {"path": "docs/a\tb.md", "description": "A"}}}
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")
        with self.assertRaises(DcrError) as caught:
            load_manifest(self.root)
        self.assertIn("control character", caught.exception.issues[0].message)
        # Not the code of a path that leaves the root: this one does not.
        self.assertEqual(caught.exception.codes, [E.INVALID_MANIFEST])
        document["files"]["a"]["path"] = "../a\tb.md"
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")
        with self.assertRaises(DcrError) as caught:
            load_manifest(self.root)
        self.assertEqual(caught.exception.codes, [E.PATH_OUTSIDE_ROOT])


class LineBreaks(ProjectCase):
    """U+2028, U+2029 and U+0085 end a line for `str.splitlines` as a line feed does. They passed
    in a name and in a description, and JSON writes them as they are: one line of a report,
    one record of the log, became two."""

    SEPARATORS = (0x0B, 0x0C, 0x1C, 0x1D, 0x1E, 0x85, 0x2028, 0x2029)

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")

    def test_a_name_holding_one_is_set_aside(self):
        names = ["line" + chr(0x2028) + "sep.md", "para" + chr(0x2029) + "sep.md"]
        try:
            for name in names:
                (self.root / "docs" / name).write_text("# Odd\n", encoding="utf-8")
        except (OSError, ValueError):
            listing = (sorted(["docs/a.md", *(f"docs/{name}" for name in names)]), [], [])
            patcher = mock.patch("dcr.project.find_documents", return_value=listing)
            patcher.start()
            self.addCleanup(patcher.stop)
        reason = "its name contains a control character (a tab, a line break...)"
        aside = [{"path": f"docs/line{MARK}sep.md", "reason": reason}, {"path": f"docs/para{MARK}sep.md", "reason": reason}]
        outcome = api.init_project(self.root, mcp=False)
        self.assertEqual((outcome.data["indexed"], outcome.data["skipped"]), (1, aside))
        self.assertEqual(len(outcome.text.splitlines()), outcome.text.count("\n"))
        self.assertTrue(api.validate_base(self.root).ok)

    def test_a_description_is_one_line_for_every_reader_of_lines(self):
        for code in self.SEPARATORS:
            with self.subTest(code=hex(code)):
                document = {"schema_version": 2, "files": {"a": {"path": "docs/a.md", "description": "one" + chr(code) + "two"}}}
                (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")
                with self.assertRaises(DcrError) as caught:
                    load_manifest(self.root)
                self.assertIn("'description' must be a single line", caught.exception.issues[0].message)
        document["files"]["a"]["description"] = "one\ttwo"  # a tab ends no line
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")
        listed = api.catalog(self.root)
        self.assertTrue(listed.ok)
        self.assertEqual(len(listed.text.splitlines()), listed.text.count("\n"))

    def test_one_call_is_one_line_of_the_log(self):
        project.init(self.root, mcp=False)
        log = self.root / "calls.jsonl"
        asked = ["a" + chr(0x2028) + "b", "a" + chr(0x2029) + "b", "a" + chr(0x85) + "b"]
        with mock.patch.dict(os.environ, {"DCR_LOG": str(log)}):
            for sequence in asked:
                self.assertFalse(api.resolve_context(self.root, sequence).ok)
        lines = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual([json.loads(line)["sequence"] for line in lines], asked)  # escaped, not lost

    def test_one_answer_is_one_line_of_the_stream(self):
        body = "one" + chr(0x2028) + "two" + chr(0x2029) + "three" + chr(0x85) + "four\n"
        self.doc("docs/a.md", body)
        project.init(self.root, mcp=False)
        request = '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"resolve","arguments":{"sequence":"a"}}}\n'
        answers = io.BytesIO()
        serve(str(self.root), io.BytesIO(request.encode("utf-8")), answers)
        lines = answers.getvalue().decode("utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn(body, json.loads(lines[0])["result"]["content"][0]["text"])  # the document, to the character


class CaseForReal(ProjectCase):
    """Two names that differ only by case, on a disk that tells them apart (simulated in test_regressions)."""

    def test_one_is_indexed_and_the_other_named(self):
        self.doc("docs/a.md", "# Lower\n")
        self.doc("docs/A.md", "# Upper\n")
        if len(os.listdir(self.root / "docs")) < 2:
            self.skipTest("this disk ignores case: one file, not two")
        report = project.init(self.root, mcp=False)
        self.assertEqual(report["indexed"], 1)
        self.assertEqual(report["skipped"], [{"path": "docs/a.md", "reason": "same path as another document except for case"}])
        self.assertEqual(self.manifest()["files"]["a"]["path"], "docs/A.md")
        self.assertTrue(api.validate_base(self.root).ok)
        self.assertIn("# Upper", api.resolve_context(self.root, "a").text)
        self.assertTrue(project.sync(self.root)["in_sync"])


class NotText(RootCase):
    """Half of a character pair cannot be written as UTF-8: one of them, in the manifest or
    in a request, ended a command in a traceback and the MCP session for good."""

    def setUp(self):
        super().setUp()
        self.build({"a": "A\n"})
        self.text = (self.root / "dcr.json").read_text(encoding="utf-8")

    def test_a_manifest_holding_half_of_a_pair_is_refused(self):
        for where, changed in (
            ("description", self.text.replace("About a", "About a " + ESCAPED_HALF)),
            ("group", self.text.replace('"redirects"', '"groups": {"files' + ESCAPED_HALF + '": "x"}, "redirects"')),
            ("key", self.text.replace('"redirects"', '"odd' + ESCAPED_HALF + '": 1, "redirects"')),
        ):
            with self.subTest(where=where):
                self.assertNotEqual(changed, self.text)
                self.write_manifest(changed)
                for outcome in (api.catalog(self.root), api.validate_base(self.root), api.resolve_context(self.root, "a")):
                    self.assertEqual(codes(outcome), [E.INVALID_MANIFEST])
                    self.assertIn("half of a character pair", outcome.text)
                    outcome.text.encode("utf-8")

    def test_a_whole_pair_written_as_escapes_is_accepted(self):
        self.write_manifest(self.text.replace("About a", "About a " + ESCAPED_PAIR))
        listed = api.catalog(self.root)
        self.assertTrue(listed.ok)
        self.assertIn("About a " + chr(0x1F389), listed.text)

    def test_a_request_that_is_not_text_gets_an_answer(self):
        requests = (
            lambda: api.catalog(self.root, "x" + HALF),
            lambda: api.resolve_context(self.root, "a" + NOT_UTF8),
            lambda: api.resolve_context(self.root, "a", HALF),
            lambda: api.plan_context(self.root, "@" + HALF),
        )
        for request in requests:
            outcome = request()
            self.assertFalse(outcome.ok)
            outcome.text.encode("utf-8")
        self.assertIn(f"unknown group 'x{MARK}'", requests[0]().text)

    def test_the_log_survives_such_a_request(self):
        log = self.root / "calls.jsonl"
        with mock.patch.dict(os.environ, {"DCR_LOG": str(log)}):
            self.assertFalse(api.resolve_context(self.root, "a" + NOT_UTF8).ok)
            self.assertTrue(api.resolve_context(self.root, "a").ok)
        self.assertEqual(len(log.read_text(encoding="utf-8").splitlines()), 2)

    def test_the_server_outlives_what_it_cannot_write(self):
        requests = [
            '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"catalog","arguments":{"groups":"x%s"}}}' % ESCAPED_HALF,
            '{"jsonrpc":"2.0","id":"%s","method":"ping"}' % ESCAPED_HALF,
            '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"resolve","arguments":{"sequence":"a"}}}',
        ]
        answers = io.BytesIO()
        self.assertEqual(serve(str(self.root), io.BytesIO(("\n".join(requests) + "\n").encode("utf-8")), answers), 0)
        replies = [json.loads(line) for line in answers.getvalue().decode("utf-8").splitlines()]
        self.assertEqual([reply["id"] for reply in replies], [1, "?", 3])
        self.assertIn("unknown group", replies[0]["result"]["content"][0]["text"])
        self.assertIn("[dcr:", replies[2]["result"]["content"][0]["text"])

    def test_the_command_line_writes_what_it_can(self):
        class Screen:
            buffer = io.BytesIO()

        with mock.patch.object(sys, "stdout", Screen):
            self.assertEqual(cli._emit(api.Outcome(True, "a" + HALF + "\n", {}), False), 0)
        self.assertEqual(Screen.buffer.getvalue(), b"a?\n")


class SpecialFiles(ProjectCase):
    """A pipe can carry the name of a document: reading it waited forever, in `init`, `validate`, `resolve` and `plan`."""

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")

    def every_command_answers(self) -> None:
        for command in (["validate"], ["resolve", "a"]):
            done = run(*command, cwd=self.root)
            self.assertEqual(done.returncode, 1)
            self.assertIn("IO_ERROR: file 'a' cannot be read: not a regular file", done.stdout.decode("utf-8"))
        self.assertIn("  a UNREADABLE (IO_ERROR)", run("plan", "a", cwd=self.root).stdout.decode("utf-8"))
        self.assertIn("  a UNREADABLE - Alpha", run("catalog", cwd=self.root).stdout.decode("utf-8"))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no named pipe on this system")
    def test_a_pipe_named_like_a_document_is_set_aside(self):
        os.mkfifo(self.root / "docs" / "pipe.md")
        aside = [{"path": "docs/pipe.md", "reason": "not a regular file"}]
        report = json.loads(run("init", "--no-mcp", "--json", cwd=self.root).stdout.decode("utf-8"))
        self.assertEqual((report["indexed"], report["skipped"]), (1, aside))
        synced = json.loads(run("sync", "--json", cwd=self.root).stdout.decode("utf-8"))
        self.assertEqual((synced["in_sync"], synced["skipped"]), (True, aside))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no named pipe on this system")
    def test_an_indexed_document_replaced_by_a_pipe(self):
        project.init(self.root, mcp=False)
        (self.root / "docs" / "a.md").unlink()
        os.mkfifo(self.root / "docs" / "a.md")
        self.every_command_answers()

    def test_an_indexed_document_replaced_by_a_folder(self):
        project.init(self.root, mcp=False)
        (self.root / "docs" / "a.md").unlink()
        (self.root / "docs" / "a.md").mkdir()
        self.every_command_answers()


class ClosedFolders(ProjectCase):
    """A folder that cannot be read was skipped in silence: `init` left its documents out without
    a word, and `sync` took them for deleted and dropped their entries, descriptions included."""

    CLOSED = [{"path": "docs/shut", "reason": "this folder cannot be read: Permission denied"}]

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")
        self.doc("docs/shut/b.md", "# Beta\n")

    def indexed(self) -> bytes:
        project.init(self.root, mcp=False)
        document = self.manifest()
        document["files"]["b"]["description"] = "Written by hand"
        document["redirects"] = {"both": {"sequence": "a b", "description": "Both"}}
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")
        return (self.root / "dcr.json").read_bytes()

    def close(self) -> None:
        """Close docs/shut for real where the system allows it, else answer as the system would."""
        shut = self.root / "docs" / "shut"
        if os.name == "posix":
            os.chmod(shut, 0)
            self.addCleanup(os.chmod, shut, 0o755)
            if not os.access(shut, os.R_OK):
                return
            os.chmod(shut, 0o755)  # this user may read anywhere: simulate
        real_stat, real_walk = os.stat, os.walk
        closed = os.path.normcase(os.path.abspath(shut))

        def inside(path) -> bool:
            """This folder and what it holds, nothing else: "shut" may well be part of the path of the temporary folder."""
            if not isinstance(path, (str, os.PathLike)) or not isinstance(os.fspath(path), str):
                return False  # a file descriptor, a path in bytes
            spelled = os.path.normcase(os.path.abspath(os.fspath(path)))
            return spelled == closed or spelled.startswith(closed + os.sep)

        def stat(path, *args, **kwargs):
            if inside(path):
                raise PermissionError(13, "Permission denied", os.fspath(path))
            return real_stat(path, *args, **kwargs)

        def walk(top, onerror=None, **kwargs):
            for folder, subfolders, files in real_walk(top, onerror=onerror, **kwargs):
                if "shut" in subfolders and inside(os.path.join(folder, "shut")):
                    subfolders.remove("shut")
                    onerror(PermissionError(13, "Permission denied", os.path.join(folder, "shut")))
                yield folder, subfolders, files

        for target, replacement in (("os.stat", stat), ("os.walk", walk)):
            patcher = mock.patch(target, side_effect=replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_sync_keeps_the_entries_of_a_folder_it_cannot_read(self):
        before = self.indexed()
        self.close()
        for check in (True, False):
            with self.subTest(check=check):
                outcome = api.sync_project(self.root, check=check)
                self.assertEqual((outcome.data["removed"], outcome.data["added"], outcome.data["broken_redirects"]), ([], [], []))
                self.assertEqual((outcome.data["skipped"], outcome.data["in_sync"], outcome.data["verified"]), (self.CLOSED, True, False))
                self.assertIn("  skipped docs/shut (this folder cannot be read: Permission denied)\n", outcome.text)
                self.assertEqual((self.root / "dcr.json").read_bytes(), before)

    def test_a_check_does_not_answer_for_what_it_could_not_read(self):
        # A document deleted or added in the closed folder would go unseen: the check said "in sync" and passed.
        self.indexed()
        self.assertEqual(api.sync_project(self.root, check=True).text, "dcr sync | in sync\n")
        self.close()
        checked = api.sync_project(self.root, check=True)
        self.assertFalse(checked.ok)
        self.assertEqual(codes(checked), [E.IO_ERROR])
        self.assertEqual(checked.text.splitlines()[0], "dcr sync | cannot be checked: what is listed below could not be read")
        plain = api.sync_project(self.root)
        self.assertTrue(plain.ok)  # nothing to write, and nothing hidden: said in the first line
        self.assertEqual(plain.text.splitlines()[0], "dcr sync | in sync, as far as could be read")

    @unittest.skipUnless(os.name == "posix", "a folder cannot be closed this way on Windows")
    def test_the_exit_code_of_a_check_for_real(self):
        self.indexed()
        (self.root / "docs" / "shut" / "b.md").unlink()
        self.doc("docs/shut/new.md", "# New\n")
        shut = self.root / "docs" / "shut"
        os.chmod(shut, 0)
        self.addCleanup(os.chmod, shut, 0o755)
        if os.access(shut, os.R_OK):
            self.skipTest("this user may read anywhere")
        done = run("sync", "--check", cwd=self.root)
        self.assertEqual(done.returncode, 1)
        self.assertIn("dcr sync | cannot be checked", done.stdout.decode("utf-8"))

    def test_init_names_the_folder_it_could_not_read(self):
        self.close()
        report = project.init(self.root, mcp=False)
        self.assertEqual((report["indexed"], report["skipped"]), (1, self.CLOSED))

    def test_a_document_that_cannot_be_reached_keeps_its_entry(self):
        # The folder lists, but the system refuses to say whether the document is there.
        before = self.indexed()
        real = os.stat

        def stat(path, *args, **kwargs):
            if os.fspath(path).endswith("b.md"):
                raise OSError(5, "Input/output error", os.fspath(path))
            return real(path, *args, **kwargs)

        listing = (["docs/a.md"], [], [])
        with mock.patch("dcr.project.find_documents", return_value=listing), mock.patch("os.stat", side_effect=stat):
            report = project.sync(self.root)
            checked = api.sync_project(self.root, check=True)
        kept = [{"path": "docs/shut/b.md", "reason": "this document cannot be reached (Input/output error): its entry is kept as it is"}]
        self.assertEqual((report["removed"], report["skipped"], report["in_sync"], report["verified"]), ([], kept, True, False))
        self.assertFalse(checked.ok)
        self.assertEqual((self.root / "dcr.json").read_bytes(), before)

    def test_a_document_that_is_really_gone_is_still_removed(self):
        self.indexed()
        (self.root / "docs" / "shut" / "b.md").unlink()
        (self.root / "docs" / "shut").rmdir()
        report = project.sync(self.root)
        self.assertEqual((report["removed"], report["broken_redirects"]), (["b"], ["@both"]))


class PathsThatCannotExist(ProjectCase):
    """"Cannot look" went too far: an entry whose path cannot exist on this machine was kept for
    ever. `sync` said "in sync" at every run, `validate` failed on it, and only an edit by hand
    got out of it."""

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")
        self.doc("docs/b.md", "# Beta\n")
        project.init(self.root, mcp=False)

    def repoint(self, path: str) -> None:
        document = self.manifest()
        document["files"]["b"] = {"path": path, "description": "Written by hand"}
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")
        (self.root / "docs" / "b.md").unlink()

    def dropped(self) -> None:
        report = project.sync(self.root)
        self.assertEqual((report["removed"], report["verified"]), (["b"], True))
        self.assertEqual(report["removed_entries"][0]["description"], "Written by hand")  # shown, so it can be copied back
        self.assertTrue(api.validate_base(self.root).ok)
        self.assertTrue(api.sync_project(self.root, check=True).ok)

    def test_what_counts_as_gone_and_what_does_not(self):
        real = os.stat

        def answering(error):
            def stat(path, *args, **kwargs):
                if os.fspath(path).endswith("b.md"):
                    raise error
                return real(path, *args, **kwargs)

            return stat

        refused_by_windows = OSError(errno.EINVAL, "The filename, directory name, or volume label syntax is incorrect")
        refused_by_windows.winerror = 123  # as Windows answers for `what?.md`
        cases = (
            (OSError(errno.ENAMETOOLONG, "File name too long"), (True, "")),
            (OSError(errno.ELOOP, "Too many levels of symbolic links"), (True, "")),
            (refused_by_windows, (True, "")),
            (OSError(errno.EINVAL, "Invalid argument"), (None, "Invalid argument")),
            (OSError(errno.EIO, "Input/output error"), (None, "Input/output error")),
            (PermissionError(errno.EACCES, "Permission denied"), (None, "Permission denied")),
        )
        for error, expected in cases:
            with self.subTest(error=error.strerror), mock.patch("os.stat", side_effect=answering(error)):
                self.assertEqual(project._is_gone(self.root, "docs/b.md"), expected)
        self.assertEqual(project._is_gone(self.root, "docs/a.md"), (False, ""))
        self.assertEqual(project._is_gone(self.root, "docs/none.md"), (True, ""))

    def test_a_name_longer_than_the_system_allows(self):
        self.repoint("docs/" + "x" * 300 + ".md")
        self.dropped()

    @unittest.skipUnless(os.name == "nt", "an ordinary name outside Windows")
    def test_a_name_windows_cannot_hold(self):
        self.repoint("docs/what?.md")
        self.dropped()

    def test_a_link_that_leads_back_to_itself(self):
        self.repoint("docs/loop.md")
        try:
            os.symlink("loop.md", self.root / "docs" / "loop.md")
        except (OSError, NotImplementedError):
            self.skipTest("no symbolic link on this machine")
        self.dropped()


class Links(ProjectCase):
    """An index that is a link to a file kept elsewhere was replaced by a file: `sync` said
    "dcr.json updated", and the file the link pointed to stayed as it was."""

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")
        self.elsewhere = self.root.parent / "shared"
        self.elsewhere.mkdir()

    def link(self, name: str, content: str | None) -> Path:
        target = self.elsewhere / name
        if content is not None:
            target.write_text(content, encoding="utf-8")
        try:
            os.symlink(target, self.root / name)
        except (OSError, NotImplementedError):
            self.skipTest("no symbolic link on this machine")
        return target

    def test_an_index_that_is_a_link_is_left_as_it_is(self):
        project.init(self.root, mcp=False)
        text = (self.root / "dcr.json").read_text(encoding="utf-8")
        (self.root / "dcr.json").unlink()
        target = self.link("dcr.json", text)
        self.assertEqual(api.sync_project(self.root).text, "dcr sync | in sync\n")  # read through the link
        self.doc("docs/b.md", "# Beta\n")
        outcome = api.sync_project(self.root)
        self.assertEqual(codes(outcome), [E.IO_ERROR])
        self.assertIn("dcr.json is a link and is left as it is", outcome.text)
        self.assertTrue((self.root / "dcr.json").is_symlink())
        self.assertEqual(target.read_text(encoding="utf-8"), text)
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ["dcr.json", "docs"])

    def test_a_server_declaration_that_is_a_link(self):
        target = self.link(".mcp.json", '{"mcpServers": {}}')
        self.assertEqual(project.init(self.root)["mcp"], "left alone (a link: declare the server in the file it points to)")
        self.assertTrue((self.root / ".mcp.json").is_symlink())
        self.assertEqual(target.read_text(encoding="utf-8"), '{"mcpServers": {}}')

    def test_links_to_nothing(self):
        self.link(".mcp.json", None)
        self.assertEqual(project.init(self.root)["mcp"], "left alone (a link: declare the server in the file it points to)")
        (self.root / "dcr.json").unlink()
        self.link("dcr.json", None)
        outcome = api.init_project(self.root, mcp=False)
        self.assertEqual(codes(outcome), [E.IO_ERROR])
        self.assertTrue((self.root / "dcr.json").is_symlink())
        self.assertFalse((self.elsewhere / "dcr.json").exists())

    def test_the_same_where_no_link_can_be_made(self):
        project.init(self.root, mcp=False)
        before = (self.root / "dcr.json").read_bytes()
        self.doc("docs/b.md", "# Beta\n")
        with mock.patch("os.path.islink", side_effect=lambda path: os.fspath(path).endswith("dcr.json")):
            outcome = api.sync_project(self.root)
        self.assertEqual(codes(outcome), [E.IO_ERROR])
        self.assertIn("dcr.json is a link and is left as it is: replace the link by the file it points to", outcome.text)
        self.assertEqual((self.root / "dcr.json").read_bytes(), before)
        self.assertEqual(project.sync(self.root)["added"], ["b"])


class IndexThatIsNotAFile(ProjectCase):
    """A pipe, a device or an enormous file named dcr.json or .mcp.json was read to the end, which never came."""

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")

    def test_only_what_is_needed_of_an_enormous_index_is_read(self):
        project.init(self.root, mcp=False)
        asked = []
        real = open

        class Counting:
            def __init__(self, handle):
                self.handle = handle

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                self.handle.close()

            def read(self, size=-1):
                asked.append(size)
                return self.handle.read(size)

        def opening(path, mode="r", *args, **kwargs):
            handle = real(path, mode, *args, **kwargs)
            return Counting(handle) if os.fspath(path).endswith("dcr.json") and mode == "rb" else handle

        with mock.patch("dcr.manifest.open", side_effect=opening, create=True), mock.patch("dcr.manifest.MAX_MANIFEST_BYTES", 40):
            outcome = api.catalog(self.root)
        self.assertEqual(codes(outcome), [E.INVALID_MANIFEST])
        self.assertIn("larger than 40 bytes", outcome.text)
        self.assertEqual(asked, [41])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no named pipe on this system")
    def test_a_pipe_named_like_the_index(self):
        os.mkfifo(self.root / "dcr.json")
        for command in (["catalog"], ["validate"], ["sync"], ["resolve", "a"]):
            done = run(*command, cwd=self.root)
            self.assertEqual(done.returncode, 1)
            self.assertIn("IO_ERROR: cannot read dcr.json: not a regular file", done.stdout.decode("utf-8"))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no named pipe on this system")
    def test_a_pipe_named_like_the_server_declaration(self):
        os.mkfifo(self.root / ".mcp.json")
        done = run("init", cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(".mcp.json: left alone (not a regular file)", done.stdout.decode("utf-8"))
        self.assertTrue(api.validate_base(self.root).ok)

    def test_a_folder_named_like_the_server_declaration(self):
        (self.root / ".mcp.json").mkdir()
        self.assertEqual(project.init(self.root)["mcp"], "left alone (not a regular file)")

    def test_a_tool_whose_path_cannot_be_written(self):
        odd = {"command": "/opt/caf" + NOT_UTF8 + "/bin/python", "args": ["-m", "dcr", "mcp"]}
        with mock.patch("dcr.project.server_entry", return_value=odd):
            outcome = api.init_project(self.root)
        self.assertTrue(outcome.ok)  # the index is there: only the declaration is missing
        self.assertIn(".mcp.json: not written (the path of this tool is not valid UTF-8", outcome.text)
        self.assertFalse((self.root / ".mcp.json").exists())
        self.assertTrue(api.validate_base(self.root).ok)

    def test_a_server_declaration_that_cannot_be_written_back_is_not_blamed_on_the_tool(self):
        # The same message was given when the half pair sat in the file already there.
        text = '{"mcpServers": {"other": {"command": "x", "args": ["' + ESCAPED_HALF + '"]}}}'
        (self.root / ".mcp.json").write_text(text, encoding="utf-8")
        report = project.init(self.root)
        self.assertEqual(report["mcp"], "left alone (it cannot be written back: half of a character pair, or brackets nested too deeply)")
        self.assertEqual((self.root / ".mcp.json").read_text(encoding="utf-8"), text)


class CommandName(unittest.TestCase):
    """The advice printed by `init` named `python`, a command most Linux systems do not have."""

    SPACED = "C:\\Program Files\\Py\\python.exe"

    def named(self, interpreter: str, on_path: dict, windows: bool = False, this_tool: bool = True, py: str | None = None) -> str:
        """The advice given when this interpreter runs the tool and the PATH holds these commands.

        `this_tool`: whether a `dcr` found on the PATH answers that it is this version.
        `py`: the interpreter that the launcher `py` says it starts, when the PATH holds it.
        """
        project._py_starts.cache_clear()
        self.addCleanup(project._py_starts.cache_clear)
        with contextlib.ExitStack() as stack:
            # `_which`, not `shutil.which`: a path written for Windows is a name in the current
            # folder for another system, and a program of the current folder is never taken.
            stack.enter_context(mock.patch.object(project, "_which", side_effect=on_path.get))
            stack.enter_context(mock.patch.object(sys, "executable", interpreter))
            stack.enter_context(mock.patch.object(project, "WINDOWS", windows))
            stack.enter_context(mock.patch.object(project, "_is_this_tool", return_value=this_tool))
            stack.enter_context(mock.patch.object(project, "_answer", return_value=py))
            return project.command_name()

    def test_the_interpreter_is_named_as_it_is_called_here(self):
        for interpreter, name in (
            ("/usr/bin/python3", "python3"),
            ("C:\\Python313\\python.exe", "python"),
            ("C:\\Python313\\PYTHON.EXE", "PYTHON"),
        ):
            with self.subTest(interpreter=interpreter):
                self.assertEqual(self.named(interpreter, {name: interpreter}), f"{name} -m dcr")
        self.assertEqual(self.named("", {}), "python -m dcr")
        self.assertEqual(self.named("/usr/bin/python3", {"dcr": "/usr/local/bin/dcr"}), "dcr")

    def test_the_whole_path_when_the_short_name_would_start_something_else(self):
        # Nothing under that name, or another Python that may not have this tool: the advice named it all the same.
        self.assertEqual(self.named("/opt/venv/bin/python", {}), "/opt/venv/bin/python -m dcr")
        self.assertEqual(self.named("/opt/venv/bin/python3", {"python3": "/usr/bin/python3"}), "/opt/venv/bin/python3 -m dcr")
        self.assertEqual(self.named("/opt/my venv/bin/python", {}), "'/opt/my venv/bin/python' -m dcr")
        self.assertEqual(self.named("C:\\Py\\python.exe", {}, windows=True), "C:\\Py\\python.exe -m dcr")

    def test_a_path_with_a_space_on_windows(self):
        # Third review. Between double quotes, the path was a text for PowerShell, which refused what followed.
        self.assertEqual(self.named(self.SPACED, {}, windows=True), f"& '{self.SPACED}' -m dcr")
        self.assertEqual(self.named("C:\\Users\\O'Neil\\python.exe", {}, windows=True), "& 'C:\\Users\\O''Neil\\python.exe' -m dcr")
        # The launcher is short and the same in every terminal, when it starts this very interpreter.
        launcher = {"py": "C:\\Windows\\py.exe"}
        self.assertEqual(self.named(self.SPACED, launcher, windows=True, py=self.SPACED), "py -m dcr")
        self.assertEqual(self.named(self.SPACED, launcher, windows=True, py="C:\\Other\\python.exe"), f"& '{self.SPACED}' -m dcr")
        self.assertEqual(self.named(self.SPACED, launcher, windows=True, py=None), f"& '{self.SPACED}' -m dcr")  # it cannot be run
        self.assertEqual(self.named(self.SPACED, {}, windows=True, py=self.SPACED), f"& '{self.SPACED}' -m dcr")  # it is not there

    @unittest.skipUnless(os.name == "nt", "PowerShell is the terminal of Windows")
    def test_powershell_takes_the_advice_for_real(self):
        with tempfile.TemporaryDirectory() as folder:
            spaced = os.path.join(folder, "it's a folder")
            os.mkdir(spaced)
            program = os.path.join(spaced, "python.cmd")
            Path(program).write_text("@echo off\r\necho ran with %*\r\n", encoding="ascii")
            advice = self.named(program, {}, windows=True)
            self.assertTrue(advice.startswith("& '") and advice.endswith("' -m dcr"), advice)
            done = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", f"{advice} validate"], capture_output=True, timeout=120
            )
            self.assertEqual((done.returncode, done.stdout.strip()), (0, b"ran with -m dcr validate"), done.stderr)

    def test_a_dcr_on_the_path_that_is_another_version_is_not_named(self):
        # Third review. Any program named `dcr` was taken for this tool, in the advice and in .mcp.json.
        on_path = {"dcr": "/usr/local/bin/dcr", "python3": "/usr/bin/python3"}
        self.assertEqual(self.named("/usr/bin/python3", on_path, this_tool=False), "python3 -m dcr")
        with mock.patch("dcr.project.shutil.which", side_effect=on_path.get):
            with mock.patch.object(project, "_is_this_tool", return_value=True):
                self.assertEqual(project.server_entry(), {"command": "dcr", "args": ["mcp"]})
            with mock.patch.object(project, "_is_this_tool", return_value=False):
                entry = project.server_entry()
        self.assertEqual((entry["command"], entry["args"]), (sys.executable, ["-m", "dcr", "mcp"]))

    def test_a_program_named_dcr_is_asked_which_version_it_is(self):
        with tempfile.TemporaryDirectory() as folder:

            def program(name: str, line: str) -> str:
                """A program that does one thing, in the form this system starts without help."""
                if os.name == "nt":
                    path, text = os.path.join(folder, name + ".cmd"), f"@echo off\r\n{line}\r\n"
                else:
                    path, text = os.path.join(folder, name), f"#!/bin/sh\n{line}\n"
                Path(path).write_text(text, encoding="ascii")
                os.chmod(path, 0o755)
                return path

            self.assertTrue(project._is_this_tool(program("same", f"echo dcr {__version__}")))
            self.assertFalse(project._is_this_tool(program("older", "echo dcr 2.1.0")))
            self.assertFalse(project._is_this_tool(program("longer", f"echo dcr {__version__}0")))
            self.assertFalse(project._is_this_tool(program("failing", f"echo dcr {__version__}\n" + ("exit /b 3" if os.name == "nt" else "exit 3"))))
            self.assertFalse(project._is_this_tool(os.path.join(folder, "nothing-there")))

    def test_the_interpreter_of_a_virtual_environment_is_not_the_one_it_links_to(self):
        with tempfile.TemporaryDirectory() as folder:
            link = os.path.join(folder, os.path.basename(sys.executable))
            try:
                os.symlink(sys.executable, link)
            except (OSError, NotImplementedError):
                self.skipTest("no symbolic link on this machine")
            name = os.path.basename(link)
            name = name[:-4] if name.lower().endswith(".exe") else name
            advice = self.named(link, {name: sys.executable}, windows=os.name == "nt")
            self.assertEqual(advice.replace("& ", "").replace("'", ""), f"{link} -m dcr")  # quoted or not, as the path asks
            self.assertEqual(self.named(sys.executable, {name: sys.executable}), f"{name} -m dcr")


class Rights(ProjectCase):
    """Replacing a file needs rights on its folder, not on the file: a read-only index was
    rewritten on Linux, and an error named a temporary file nobody had asked for."""

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")
        project.init(self.root, mcp=False)
        self.index = self.root / "dcr.json"
        self.before = self.index.read_bytes()

    def refused(self) -> None:
        outcome = api.sync_project(self.root)
        self.assertEqual(codes(outcome), [E.IO_ERROR])
        self.assertIn("system error on 'dcr.json': Permission denied", outcome.text)
        self.assertEqual(self.index.read_bytes(), self.before)

    def test_a_read_only_index_is_left_alone(self):
        # For the administrator too, who may write anywhere: nobody is meant to write this file.
        os.chmod(self.index, 0o444)
        self.addCleanup(os.chmod, self.index, 0o644)
        self.doc("docs/b.md", "# Beta\n")
        self.refused()
        with mock.patch("os.access", return_value=True):  # the answer the administrator gets
            self.refused()
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ["dcr.json", "docs"])  # no temporary file left
        os.chmod(self.index, 0o644)
        self.assertEqual(project.sync(self.root)["added"], ["b"])

    @unittest.skipUnless(os.name == "posix", "a folder cannot be closed to writing this way on Windows")
    def test_a_read_only_folder_for_real(self):
        self.doc("docs/b.md", "# Beta\n")
        os.chmod(self.root, 0o555)
        self.addCleanup(os.chmod, self.root, 0o755)
        if os.access(self.root, os.W_OK):
            self.skipTest("this user may write anywhere")
        self.refused()

    def test_the_error_names_the_index_not_a_temporary_file(self):
        self.doc("docs/b.md", "# Beta\n")
        refused = PermissionError(13, "Permission denied", str(self.root / "dcr.json.x1y2.tmp"))
        with mock.patch("dcr.project.tempfile.mkstemp", side_effect=refused):
            self.refused()

    def test_sync_does_not_empty_the_index(self):
        (self.root / "docs" / "a.md").unlink()
        self.assertEqual(api.sync_project(self.root, check=True).data["removed"], ["a"])
        outcome = api.sync_project(self.root)
        self.assertEqual(codes(outcome), [E.IO_ERROR])
        self.assertIn("every indexed document is gone and none was found under: docs", outcome.text)
        self.assertNotIn("set aside", outcome.text)
        self.assertEqual(self.index.read_bytes(), self.before)

    def test_the_last_document_replaced_by_one_that_cannot_be_indexed(self):
        # "None was found" was said of documents that had been found and set aside, and the reason was lost.
        (self.root / "docs" / "a.md").unlink()
        self.doc("docs/guide.md", "# Guide\n".encode("utf-16"))
        outcome = api.sync_project(self.root)
        self.assertEqual(codes(outcome), [E.IO_ERROR])
        self.assertIn("every indexed document is gone and none of those found can be indexed under: docs", outcome.text)
        self.assertTrue(outcome.text.endswith(" - set aside: docs/guide.md (not valid UTF-8)\n"))
        self.assertEqual(self.index.read_bytes(), self.before)


if __name__ == "__main__":
    unittest.main()
