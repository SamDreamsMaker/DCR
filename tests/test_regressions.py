"""Defects found in review. Each test failed before its fix; the number is the one of the finding."""

import contextlib
import errno
import io
import json
import os
import shutil
import sys
import unicodedata
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from dcr import api, manifest, project
from dcr import errors as E
from dcr.errors import DcrError
from dcr.manifest import Limits, load_manifest
from dcr.mcp_server import serve
from dcr.resolver import block_overhead

from .support import PROJECT, RootCase, run_cli
from .test_project import ProjectCase

BOM = chr(0xFEFF)


def codes(outcome) -> list[str]:
    return [error["code"] for error in outcome.data["errors"]]


def link_folder(link: Path, target: Path) -> bool:
    """Make `link` point to the folder `target`: a symbolic link, or a junction where links need a privilege."""
    try:
        os.symlink(target, link, target_is_directory=True)
        return True
    except (OSError, NotImplementedError):
        pass
    try:
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
        return True
    except (ImportError, AttributeError, OSError):
        return False


class SourceFolders(ProjectCase):
    """1. `init --docs ./docs` wrote a manifest that no command could load afterwards."""

    def test_any_spelling_of_a_folder_gives_a_valid_index(self):
        self.doc("docs/a.md")
        for spelling in ("./docs", ".\\docs", "docs/", "docs\\", "docs/../docs", str(self.root / "docs")):
            with self.subTest(spelling=spelling):
                report = project.init(self.root, [spelling], mcp=False)
                self.assertEqual(report["sources"], ["docs"])
                self.assertEqual(load_manifest(self.root).sources, ("docs",))
                self.assertTrue(api.sync_project(self.root).ok)
                (self.root / "dcr.json").unlink()

    def test_the_project_itself_and_repeated_folders(self):
        self.doc("docs/a.md")
        self.assertEqual(project.init(self.root, ["./", "."], mcp=False)["sources"], ["."])
        (self.root / "dcr.json").unlink()
        self.assertEqual(project.init(self.root, ["docs", "./docs"], mcp=False)["sources"], ["docs"])

    def test_a_folder_outside_the_project_is_refused_and_nothing_is_written(self):
        outside = self.root.parent / "outside"
        outside.mkdir()
        (outside / "x.md").write_text("# X\n", encoding="utf-8")
        for spelling in ("../outside", str(outside)):
            with self.subTest(spelling=spelling):
                outcome = api.init_project(self.root, [spelling])
                self.assertEqual(codes(outcome), [E.PATH_OUTSIDE_ROOT])
                self.assertEqual(list(self.root.iterdir()), [])

    def test_from_the_command_line(self):
        self.doc("docs/a.md", "# Alpha\n")
        done = run_cli("init", "--docs", "./docs", "--no-mcp", cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("Alpha", run_cli("catalog", cwd=self.root).stdout.decode("utf-8"))
        self.assertEqual(run_cli("sync", "--check", cwd=self.root).returncode, 0)


class NeverResolvable(ProjectCase):
    """2. A document between max_context_bytes and max_file_bytes was indexed and declared
    valid, yet no request could ever return it."""

    def test_init_and_sync_leave_it_out_and_say_why(self):
        self.doc("docs/ok.md")
        self.doc("docs/big.md", "# Big\n" + "x" * 60_000 + "\n")
        report = project.init(self.root, mcp=False)
        self.assertEqual(report["indexed"], 1)
        self.assertEqual([item["path"] for item in report["skipped"]], ["docs/big.md"])
        self.assertIn("once resolved (limit 48000)", report["skipped"][0]["reason"])
        self.doc("docs/big2.md", "# Big\n" + "y" * 60_000 + "\n")
        report = project.sync(self.root)
        self.assertEqual((report["added"], report["in_sync"]), ([], True))
        self.assertEqual(sorted(item["path"] for item in report["skipped"]), ["docs/big.md", "docs/big2.md"])
        self.assertTrue(api.validate_base(self.root).ok)

    def test_the_boundary_is_exactly_the_one_of_resolve(self):
        fits = Limits().max_context_bytes - block_overhead("edge")
        self.doc("docs/edge.md", "x" * (fits - 1) + "\n")
        self.assertEqual(project.init(self.root, mcp=False)["indexed"], 1)
        outcome = api.resolve_context(self.root, "edge")
        self.assertTrue(outcome.ok, outcome.text[:200])
        self.assertEqual(outcome.data["statistics"]["bytes_returned"], Limits().max_context_bytes)
        (self.root / "dcr.json").unlink()
        self.doc("docs/edge.md", "x" * fits + "\n")  # one byte more
        refused = api.init_project(self.root, mcp=False)  # nothing usable left, and the reason is given
        self.assertEqual(codes(refused), [E.IO_ERROR])
        self.assertIn("set aside: docs/edge.md (needs 48001 bytes once resolved", refused.text)

    def test_validate_names_the_document_and_resolve_says_it_is_hopeless(self):
        self.doc("docs/big.md", "x" * 60_000 + "\n")
        self.doc("docs/small.md")
        (self.root / "dcr.json").write_text(json.dumps({
            "schema_version": 2,
            "files": {"big": {"path": "docs/big.md", "description": "Big"}, "small": {"path": "docs/small.md", "description": "Small"}},
            "redirects": {"all": {"sequence": "big small", "description": "All"}},
        }), encoding="utf-8")
        checked = api.validate_base(self.root)
        self.assertFalse(checked.ok)
        self.assertEqual([(error["code"], error["resource_id"]) for error in checked.data["errors"]], [(E.MAX_CONTEXT_SIZE_EXCEEDED, "big")])
        for request in ("big", "small big", "@all"):
            with self.subTest(request=request):
                outcome = api.resolve_context(self.root, request)
                self.assertEqual([(error["code"], error["resource_id"]) for error in outcome.data["errors"]], [(E.MAX_CONTEXT_SIZE_EXCEEDED, "big")])
                self.assertIn("can never be resolved", outcome.text)
                self.assertNotIn("split the request", outcome.text)  # asking for less would not help


class Renames(ProjectCase):
    """3 and 6. A renamed or moved document was dropped and indexed again: the base became
    invalid (case), or the description written by hand was lost (move)."""

    def setUp(self):
        super().setUp()
        self.doc("docs/README.md", "# Alpha\n")
        self.doc("docs/b.md", "# Beta\n")
        project.init(self.root, mcp=False)
        document = self.manifest()
        document["files"]["readme"]["description"] = "Written by hand"
        document["redirects"] = {"both": {"sequence": "readme b", "description": "Both"}}
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")

    def moved_to(self, path: str) -> dict:
        report = project.sync(self.root)
        self.assertEqual((report["added"], report["removed"], report["broken_redirects"]), ([], [], []))
        self.assertEqual(report["moved"], [{"id": "readme", "from": "docs/README.md", "to": path}])
        self.assertEqual(self.manifest()["files"]["readme"], {"path": path, "description": "Written by hand"})
        self.assertTrue(api.validate_base(self.root).ok)
        self.assertIn("# Alpha", api.resolve_context(self.root, "@both").text)
        self.assertTrue(project.sync(self.root)["in_sync"])
        return report

    def test_case_only_rename_of_a_file(self):
        os.rename(self.root / "docs" / "README.md", self.root / "docs" / "Readme.md")
        self.moved_to("docs/Readme.md")

    def test_case_only_rename_of_a_folder(self):
        (self.root / "docs" / "Guide").mkdir()
        os.rename(self.root / "docs" / "README.md", self.root / "docs" / "Guide" / "README.md")
        project.sync(self.root)
        os.rename(self.root / "docs" / "Guide", self.root / "docs" / "guide")
        report = project.sync(self.root)
        self.assertEqual(report["moved"], [{"id": "readme", "from": "docs/Guide/README.md", "to": "docs/guide/README.md"}])
        self.assertEqual((report["added"], report["removed"]), ([], []))
        self.assertTrue(api.validate_base(self.root).ok)

    def test_case_only_rename_of_two_folders_holding_the_same_file_name(self):
        # The same file name twice on each side: only the path, compared without case, tells which is which.
        self.doc("docs/One/note.md", "# One\n")
        self.doc("docs/Two/note.md", "# Two\n")
        self.assertEqual(project.sync(self.root)["added"], ["note", "two-note"])
        os.rename(self.root / "docs" / "One", self.root / "docs" / "one")
        os.rename(self.root / "docs" / "Two", self.root / "docs" / "two")
        report = project.sync(self.root)
        self.assertEqual((report["added"], report["removed"]), ([], []))
        self.assertEqual(
            report["moved"],
            [
                {"id": "note", "from": "docs/One/note.md", "to": "docs/one/note.md"},
                {"id": "two-note", "from": "docs/Two/note.md", "to": "docs/two/note.md"},
            ],
        )
        self.assertTrue(api.validate_base(self.root).ok)

    def test_move_to_another_folder(self):
        (self.root / "docs" / "pay").mkdir()
        os.rename(self.root / "docs" / "README.md", self.root / "docs" / "pay" / "README.md")
        self.moved_to("docs/pay/README.md")
        self.assertIn("moved readme: docs/README.md -> docs/pay/README.md", self.reported())

    def reported(self) -> str:
        os.rename(self.root / "docs" / "pay" / "README.md", self.root / "docs" / "README.md")
        project.sync(self.root)
        os.rename(self.root / "docs" / "README.md", self.root / "docs" / "pay" / "README.md")
        outcome = api.sync_project(self.root)
        self.assertIn("| 0 added | 0 removed | 1 moved | dcr.json updated", outcome.text)
        return outcome.text

    def test_check_mode_reports_a_move_without_writing(self):
        (self.root / "docs" / "pay").mkdir()
        os.rename(self.root / "docs" / "README.md", self.root / "docs" / "pay" / "README.md")
        before = (self.root / "dcr.json").read_bytes()
        outcome = api.sync_project(self.root, check=True)
        self.assertFalse(outcome.ok)
        self.assertEqual(len(outcome.data["moved"]), 1)
        self.assertEqual((self.root / "dcr.json").read_bytes(), before)

    def test_an_ambiguous_move_is_a_removal_and_an_addition(self):
        # Two documents of the same name disappear, one appears: nothing says which one it was.
        self.doc("docs/x/note.md", "# X\n")
        self.doc("docs/y/note.md", "# Y\n")
        self.assertEqual(project.sync(self.root)["added"], ["note", "y-note"])
        (self.root / "docs" / "x" / "note.md").unlink()
        (self.root / "docs" / "y" / "note.md").unlink()
        self.doc("docs/z/note.md", "# Z\n")
        report = project.sync(self.root)
        self.assertEqual((report["moved"], report["removed"], report["added"]), ([], ["note", "y-note"], ["note"]))
        self.assertEqual(self.manifest()["files"]["note"], {"path": "docs/z/note.md", "description": "Z"})

    def test_a_removed_document_still_breaks_its_redirect(self):
        (self.root / "docs" / "README.md").unlink()
        report = project.sync(self.root, check=True)
        self.assertEqual((report["removed"], report["moved"], report["broken_redirects"]), (["readme"], [], ["@both"]))

    def test_a_renamed_document_is_dropped_with_its_description_in_view(self):
        # Outside a git repository nothing tells a renamed file from another document: the
        # entry goes, but not silently. (With git: tests.test_project.RenamedDocuments.)
        os.rename(self.root / "docs" / "README.md", self.root / "docs" / "intro.md")
        outcome = api.sync_project(self.root)
        self.assertEqual((outcome.data["removed"], outcome.data["added"], outcome.data["moved"]), (["readme"], ["intro"], []))
        self.assertIn("  removed readme (docs/README.md - Written by hand)\n", outcome.text)
        self.assertEqual(outcome.data["removed_entries"], [{"id": "readme", "path": "docs/README.md", "description": "Written by hand"}])


class CaseTwins(ProjectCase):
    """3, continued. Two names that differ only by case are one file on NTFS and APFS, and the
    manifest refuses them: only the first is indexed."""

    TWINS = (["docs/A.md", "docs/a.md"], [], [])  # what a case-sensitive disk lists

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")
        self.doc("docs/A.md", "# Alpha\n")  # a second file where the disk allows it, the same one elsewhere
        self.second = [{"path": "docs/a.md", "reason": "same path as another document except for case"}]

    def test_init_indexes_one_and_names_the_other(self):
        with mock.patch("dcr.project.find_documents", return_value=self.TWINS):
            report = project.init(self.root, mcp=False)
        self.assertEqual((report["indexed"], report["skipped"]), (1, self.second))
        self.assertEqual(self.manifest()["files"], {"a": {"path": "docs/A.md", "description": "Alpha"}})

    def test_sync_does_not_add_the_twin_of_an_indexed_document(self):
        with mock.patch("dcr.project.find_documents", return_value=self.TWINS):
            project.init(self.root, mcp=False)
            report = project.sync(self.root)
        self.assertEqual((report["added"], report["moved"], report["skipped"], report["in_sync"]), ([], [], self.second, True))
        self.assertTrue(api.validate_base(self.root).ok)


class UnusableNames(ProjectCase):
    """5, continued. A file whose name the index cannot hold made `init` fail as a whole."""

    LISTED = (["docs/a.md", "docs/b:c.md"], [], [])  # what Linux or macOS can list

    def test_it_is_set_aside_by_init_and_by_sync(self):
        self.doc("docs/a.md", "# Alpha\n")
        aside = [{"path": "docs/b:c.md", "reason": "its name contains ':' or a backslash, which a path of the index cannot hold"}]
        with mock.patch("dcr.project.find_documents", return_value=self.LISTED):
            report = project.init(self.root, mcp=False)
            self.assertEqual((report["indexed"], report["skipped"]), (1, aside))
            report = project.sync(self.root)
        self.assertEqual((report["added"], report["skipped"], report["in_sync"]), ([], aside, True))
        self.assertTrue(api.validate_base(self.root).ok)


class StableGroups(ProjectCase):
    """4. One document added outside the folder shared by the others renamed every group:
    their descriptions no longer matched and the whole base stopped loading."""

    def test_a_document_added_at_the_root_breaks_nothing(self):
        self.doc("guide/api/a.md")
        self.doc("guide/ops/b.md")
        project.init(self.root, ["."], mcp=False)
        document = self.manifest()
        document["groups"] = {"guide/api": "API rules"}
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")
        before = api.catalog(self.root, overview=True).text
        self.assertIn("  guide/api (1) - API rules: a\n", before)
        self.doc("README.md")
        self.assertEqual(project.sync(self.root)["added"], ["readme"])
        after = api.catalog(self.root, overview=True)
        self.assertTrue(after.ok)
        self.assertIn("  guide/api (1) - API rules: a\n", after.text)
        checked = api.validate_base(self.root)
        self.assertEqual((checked.ok, checked.data["warnings"]), (True, []))


class SafeWrites(ProjectCase):
    """5 and 7. `sync` wrote without checking, and both commands wrote in place: a manifest
    that no longer loaded, or an empty file after a failure, with no way back."""

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")

    def indexed(self) -> bytes:
        project.init(self.root, mcp=False)
        self.doc("docs/b.md", "# Beta\n")
        return (self.root / "dcr.json").read_bytes()

    def untouched(self, before: bytes) -> None:
        self.assertEqual((self.root / "dcr.json").read_bytes(), before)
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ["dcr.json", "docs"])  # no temporary file left

    def test_sync_does_not_write_a_manifest_that_would_not_load(self):
        before = self.indexed()
        with mock.patch("dcr.manifest.MAX_MANIFEST_BYTES", len(before) + 5):
            outcome = api.sync_project(self.root)
        self.assertEqual(codes(outcome), [E.INVALID_MANIFEST])
        self.untouched(before)

    def test_init_does_not_write_a_manifest_that_would_not_load(self):
        with mock.patch("dcr.manifest.MAX_MANIFEST_BYTES", 10):
            outcome = api.init_project(self.root)
        self.assertEqual(codes(outcome), [E.INVALID_MANIFEST])
        self.assertEqual([path.name for path in self.root.iterdir()], ["docs"])

    def test_a_refused_replacement_leaves_the_old_index(self):
        before = self.indexed()
        with mock.patch("dcr.project.os.replace", side_effect=PermissionError(13, "Access is denied")):
            outcome = api.sync_project(self.root)
        self.assertEqual(codes(outcome), [E.IO_ERROR])
        self.assertIn("Access is denied", outcome.text)
        self.untouched(before)

    def test_a_write_cut_short_leaves_the_old_index(self):
        before = self.indexed()
        with mock.patch("dcr.project.os.fsync", side_effect=OSError(28, "No space left on device")):
            outcome = api.sync_project(self.root)
        self.assertEqual(codes(outcome), [E.IO_ERROR])
        self.untouched(before)

    def test_a_replacement_refused_for_an_instant_is_retried(self):
        self.indexed()
        real, calls = os.replace, []

        def busy_once(source, target):
            calls.append(target)
            if len(calls) == 1:
                raise PermissionError(13, "The process cannot access the file")
            real(source, target)

        with mock.patch("dcr.project.os.replace", side_effect=busy_once):
            self.assertEqual(project.sync(self.root)["added"], ["b"])
        self.assertEqual(len(calls), 2)
        self.assertEqual(sorted(self.manifest()["files"]), ["a", "b"])

    def test_an_existing_server_declaration_survives_a_failed_write(self):
        (self.root / ".mcp.json").write_text('{"mcpServers": {"other": {"command": "x"}}}', encoding="utf-8")
        real = project._atomic_write

        def failing(path, text):
            if path.name == ".mcp.json":
                raise PermissionError(13, "Access is denied")
            real(path, text)

        with mock.patch("dcr.project._atomic_write", side_effect=failing):
            outcome = api.init_project(self.root)
        self.assertTrue(outcome.ok)  # the index is there and valid: only the declaration is missing
        self.assertIn(".mcp.json: not written (Access is denied)", outcome.text)
        self.assertEqual(json.loads((self.root / ".mcp.json").read_text(encoding="utf-8")), {"mcpServers": {"other": {"command": "x"}}})
        self.assertTrue(api.validate_base(self.root).ok)

    def test_written_files_end_with_a_newline_and_use_lf(self):
        project.init(self.root)
        for name in ("dcr.json", ".mcp.json"):
            raw = (self.root / name).read_bytes()
            self.assertTrue(raw.endswith(b"}\n"))
            self.assertNotIn(b"\r", raw)


class Confinement(ProjectCase):
    """8. `init` and `sync` read whatever a link pointed to, outside the project included."""

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")
        self.outside = self.root.parent / "outside"
        self.outside.mkdir()
        (self.outside / "secret.md").write_text("# Secret plans\n", encoding="utf-8")

    def test_a_linked_file_outside_the_project_is_skipped(self):
        try:
            os.symlink(self.outside / "secret.md", self.root / "docs" / "leak.md")
        except (OSError, NotImplementedError):
            self.skipTest("symbolic links to files need a privilege on this machine")
        skipped = [{"path": "docs/leak.md", "reason": "outside the project (reached through a link)"}]
        report = project.init(self.root, mcp=False)
        self.assertEqual((report["indexed"], report["skipped"]), (1, skipped))
        self.assertNotIn("Secret", (self.root / "dcr.json").read_text(encoding="utf-8"))
        report = project.sync(self.root)
        self.assertEqual((report["added"], report["skipped"], report["in_sync"]), ([], skipped, True))

    def test_a_linked_folder_outside_the_project_is_not_read(self):
        if not link_folder(self.root / "docs" / "linked", self.outside):
            self.skipTest("no way to link a folder on this machine")
        self.assertEqual(
            project._read(self.root, "docs/linked/secret.md", Limits(), manifest.Patience()),
            (None, "outside the project (reached through a link)", False),
        )
        report = project.init(self.root, mcp=False)
        self.assertEqual(report["indexed"], 1)
        self.assertNotIn("Secret", (self.root / "dcr.json").read_text(encoding="utf-8"))
        self.assertTrue(all(item["reason"].startswith("outside the project") for item in report["skipped"]))

    def test_a_source_folder_that_leads_outside_is_refused(self):
        if not link_folder(self.root / "wiki", self.outside):
            self.skipTest("no way to link a folder on this machine")
        outcome = api.init_project(self.root, ["wiki"])
        self.assertEqual(codes(outcome), [E.PATH_OUTSIDE_ROOT])
        self.assertFalse((self.root / "dcr.json").exists())


class SizesAgree(RootCase):
    """9. `validate` and `plan` counted the bytes on disk; `resolve` counts what it returns,
    delimiters included. A base declared valid could hold a redirect that never resolved."""

    CASES = (
        {"a": "A" * 60 + "\n", "b": "B" * 60 + "\n"},
        {"a": "no final newline", "b": BOM + "with a mark\r\nand windows line endings\r\n", "long-identifier-of-a-file": "é" * 40},
        {"a": "old mac\rline endings\r", "b": "\n"},
    )

    def test_validate_refuses_exactly_what_resolve_refuses(self):
        for files in self.CASES:
            with self.subTest(files=sorted(files)):
                redirects = {"all": " ".join(files)}
                self.build(files, redirects, limits={"max_context_bytes": 1_000_000})
                size = api.resolve_context(self.root, "@all").data["statistics"]["bytes_returned"]

                self.build(files, redirects, limits={"max_context_bytes": size})
                self.assertTrue(api.validate_base(self.root).ok)
                self.assertTrue(api.resolve_context(self.root, "@all").ok)
                self.assertFalse(api.plan_context(self.root, "@all").data["statistics"]["over_limit"])

                self.build(files, redirects, limits={"max_context_bytes": size - 1})
                checked = api.validate_base(self.root)
                self.assertEqual([(error["code"], error["resource_id"]) for error in checked.data["errors"]], [(E.MAX_CONTEXT_SIZE_EXCEEDED, "@all")])
                self.assertIn(f"expands to {size} bytes", checked.text)
                refused = api.resolve_context(self.root, "@all")
                self.assertEqual(codes(refused), [E.MAX_CONTEXT_SIZE_EXCEEDED])
                self.assertEqual(refused.data["errors"][0]["details"]["bytes"], size)
                planned = api.plan_context(self.root, "@all")
                self.assertTrue(planned.data["statistics"]["over_limit"])
                self.assertIn(f"over the limit of {size - 1} bytes", planned.text)

    def test_plan_announces_the_size_resolve_returns(self):
        for files in self.CASES:
            with self.subTest(files=sorted(files)):
                self.build(files)
                request = " ".join(files)
                resolved = api.resolve_context(self.root, request).data
                planned = api.plan_context(self.root, request)
                self.assertEqual(planned.data["statistics"]["bytes"], resolved["statistics"]["bytes_returned"])
                self.assertEqual(
                    [(item["id"], item["bytes"]) for item in planned.data["files"]],
                    [(item["id"], item["bytes"]) for item in resolved["resolved_files"]],
                )
                self.assertIn(f"| {resolved['statistics']['bytes_returned']} bytes", planned.text.splitlines()[0])

    def test_plan_flags_a_file_it_cannot_read(self):
        self.build({"a": "A\n", "b": "B\n"})
        (self.root / "files" / "b.md").unlink()
        planned = api.plan_context(self.root, "a b")
        self.assertTrue(planned.ok)
        self.assertIn("  b UNREADABLE (IO_ERROR)\n", planned.text)
        self.assertEqual(planned.data["files"][1], {"id": "b", "bytes": None, "est_tokens": None, "unreadable": [E.IO_ERROR]})


class SystemErrors(RootCase):
    """11. A system error ended in a traceback, or in a dead MCP call, instead of an answer."""

    def test_any_operation_turns_a_system_error_into_an_answer(self):
        self.build({"a": "A\n"})
        denied = PermissionError(13, "Access is denied", str(self.root / "dcr.json"))
        with mock.patch("dcr.project.sync", side_effect=denied):
            outcome = api.sync_project(self.root)
        self.assertEqual(codes(outcome), [E.IO_ERROR])
        self.assertIn("system error on 'dcr.json': Access is denied", outcome.text)
        self.assertNotIn(str(self.root), outcome.text)  # the name, not the full path of the machine
        with mock.patch("dcr.api.validate", side_effect=OSError(5, "Input/output error")):
            self.assertEqual(codes(api.validate_base(self.root)), [E.IO_ERROR])

    def test_a_path_the_system_cannot_resolve(self):
        self.build({"a": "A\n"}, {"r": "a"})
        for failure in (OSError(1921, "The name of the file cannot be resolved by the system"), RuntimeError("Symlink loop")):
            with self.subTest(failure=type(failure).__name__), mock.patch("pathlib.Path.resolve", side_effect=failure):
                self.assertEqual(codes(api.resolve_context(self.root, "@r")), [E.IO_ERROR])
                self.assertEqual(codes(api.validate_base(self.root)), [E.IO_ERROR])
                listed = api.catalog(self.root)
                self.assertTrue(listed.ok)
                self.assertIn("  a UNREADABLE - About a", listed.text)
                self.assertIn("UNREADABLE (IO_ERROR)", api.plan_context(self.root, "a").text)

    def test_the_manifest_is_a_folder(self):
        (self.root / "dcr.json").mkdir()
        for outcome in (api.catalog(self.root), api.resolve_context(self.root, "a"), api.validate_base(self.root), api.sync_project(self.root)):
            self.assertEqual(codes(outcome), [E.IO_ERROR])


class DeclaredLimits(ProjectCase):
    """12. `sync` applied the default size limit, not the one the manifest declares."""

    def with_limits(self, limits: dict) -> None:
        self.doc("docs/a.md", "# Alpha\n")
        project.init(self.root, mcp=False)
        document = self.manifest()
        document["limits"] = limits
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")

    def test_a_lower_file_limit_is_applied(self):
        self.with_limits({"max_file_bytes": 1000})
        self.doc("docs/c.md", "# C\n" + "c" * 5000 + "\n")
        report = project.sync(self.root)
        self.assertEqual((report["added"], report["in_sync"]), ([], True))
        self.assertEqual(report["skipped"], [{"path": "docs/c.md", "reason": "larger than 1000 bytes"}])
        self.assertTrue(api.validate_base(self.root).ok)

    def test_higher_limits_are_applied_too(self):
        self.with_limits({"max_file_bytes": 400_000, "max_context_bytes": 400_000})
        self.doc("docs/c.md", "# C\n" + "c" * 200_000 + "\n")
        self.assertEqual(project.sync(self.root)["added"], ["c"])
        self.assertTrue(api.validate_base(self.root).ok)
        self.assertTrue(api.resolve_context(self.root, "c").ok)


class LeftOutFolders(ProjectCase):
    """13. Documents under a folder named build, dist, target... were dropped without a word."""

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")
        self.doc("docs/build/pipeline.md", "# Build pipeline\n")
        self.doc("docs/node_modules/pkg/readme.md", "# Dependency\n")
        self.doc("docs/.cache/note.md", "# Cache\n")

    def test_init_and_sync_name_the_folders_they_did_not_scan(self):
        outcome = api.init_project(self.root, mcp=False)
        self.assertEqual((outcome.data["indexed"], outcome.data["ignored_folders"]), (1, ["docs/build"]))
        self.assertIn("  not scanned: docs/build (", outcome.text)
        self.assertIn("--docs", outcome.text)
        self.assertNotIn("node_modules", outcome.text)  # never documentation: no noise
        synced = api.sync_project(self.root)
        self.assertEqual((synced.ok, synced.data["in_sync"], synced.data["ignored_folders"]), (True, True, ["docs/build"]))
        self.assertIn('  not scanned: docs/build (', synced.text)
        self.assertIn('"sources"', synced.text)

    def test_naming_the_folder_indexes_it(self):
        report = project.init(self.root, ["docs", "docs/build"], mcp=False)
        self.assertEqual((report["indexed"], report["ignored_folders"]), (2, []))
        self.assertEqual(self.manifest()["files"]["pipeline"]["path"], "docs/build/pipeline.md")
        self.doc("docs/build/release.md", "# Release\n")
        report = project.sync(self.root)
        self.assertEqual((report["added"], report["ignored_folders"]), (["release"], []))

    def test_many_of_them_are_reported_on_one_line(self):
        for folder in ("app/build", "lib/build", "web/build", "web/dist"):
            self.doc(f"docs/{folder}/note.md", "# Note\n")
        outcome = api.init_project(self.root, mcp=False, dry_run=True)
        self.assertEqual(len(outcome.data["ignored_folders"]), 5)  # the contract keeps the whole list
        lines = [line for line in outcome.text.splitlines() if "not scanned" in line]
        self.assertEqual(len(lines), 1)
        self.assertIn("  not scanned: 5 folders named build (4), dist, such as docs/app/build (", lines[0])

    def test_dry_run_reports_them_too(self):
        outcome = api.init_project(self.root, mcp=False, dry_run=True)
        self.assertIn("  not scanned: docs/build (", outcome.text)
        self.assertFalse((self.root / "dcr.json").exists())


class RedirectLength(RootCase):
    """14. A redirect was checked against the default max_sequence_chars, whatever the manifest said."""

    LONG = "a " * 1200  # 2400 characters

    def test_a_raised_limit_allows_a_longer_redirect(self):
        self.build({"a": "A\n"}, {"long": self.LONG}, limits={"max_sequence_chars": 6000, "max_expansions": 6000})
        self.assertEqual(len(load_manifest(self.root).redirects["long"].refs), 1200)
        outcome = api.resolve_context(self.root, "@long")
        self.assertTrue(outcome.ok)
        self.assertEqual(outcome.data["statistics"]["duplicates_removed"], 1199)

    def test_the_default_limit_still_applies(self):
        self.build({"a": "A\n"}, {"long": self.LONG})
        with self.assertRaises(DcrError) as caught:
            load_manifest(self.root)
        self.assertEqual(caught.exception.codes, [E.INVALID_RESOURCE])

    def test_a_lowered_limit_applies_to_redirects_as_to_requests(self):
        self.build({"a": "A\n"}, {"short": "a a a a"}, limits={"max_sequence_chars": 5})
        with self.assertRaises(DcrError) as caught:
            load_manifest(self.root)
        self.assertEqual(caught.exception.codes, [E.INVALID_RESOURCE])
        self.assertEqual(caught.exception.issues[0].resource_id, "@short")


class JsonThatPythonRefuses(RootCase):
    """Later review. `json.loads` has other ways to fail than JSONDecodeError: brackets nested too
    deeply, an integer of several thousand digits. One such line ended the MCP session, one
    such file ended a command in a traceback."""

    DEEP = "[" * 100000 + "]" * 100000
    LONG = "1" * 5000
    REFUSED = hasattr(sys, "get_int_max_str_digits")  # older Pythons read an integer of any length

    def setUp(self):
        super().setUp()
        self.build({"a": "A\n"})

    def test_the_server_outlives_such_a_line(self):
        lines = [
            self.DEEP,
            '{"jsonrpc":"2.0","id":1,"method":"ping","params":%s}' % self.LONG,
            '{"jsonrpc":"2.0","id":2,"method":"ping"}',
        ]
        answers = io.BytesIO()
        self.assertEqual(serve(str(self.root), io.BytesIO(("\n".join(lines) + "\n").encode("utf-8")), answers), 0)
        replies = [json.loads(line) for line in answers.getvalue().decode("utf-8").splitlines()]
        self.assertEqual(len(replies), 3)
        self.assertEqual(replies[0]["error"]["code"], -32700)
        if self.REFUSED:
            self.assertEqual(replies[1]["error"]["code"], -32700)
        self.assertEqual(replies[2], {"jsonrpc": "2.0", "id": 2, "result": {}})

    def test_such_an_index_is_refused_as_any_other_that_is_not_json(self):
        text = (self.root / "dcr.json").read_text(encoding="utf-8")
        long = text.replace('"redirects"', '"limits": {"max_files": %s}, "redirects"' % self.LONG)
        self.assertNotEqual(long, text)
        cases = [("deep", '{"schema_version": 2, "files": %s}' % self.DEEP, "nested too deeply")]
        if self.REFUSED:
            cases.append(("long", long, "a number too long to be read"))
        for label, changed, said in cases:
            with self.subTest(label=label):
                self.write_manifest(changed)
                for outcome in (api.catalog(self.root), api.validate_base(self.root), api.sync_project(self.root)):
                    self.assertEqual(codes(outcome), [E.INVALID_MANIFEST])
                    self.assertIn("dcr.json is not valid JSON: ", outcome.text)
                    self.assertIn(said, outcome.text)

    def test_such_a_server_declaration_is_left_alone(self):
        (self.root / "dcr.json").unlink()
        cases = [self.DEEP] + (['{"mcpServers": {"x": {"port": %s}}}' % self.LONG] if self.REFUSED else [])
        for text in cases:
            with self.subTest(text=text[:20]):
                (self.root / ".mcp.json").write_text(text, encoding="utf-8")
                report = project.init(self.root, ["files"])
                self.assertEqual((report["indexed"], report["mcp"]), (1, "left alone (not valid JSON)"))
                self.assertEqual((self.root / ".mcp.json").read_text(encoding="utf-8"), text)
                (self.root / "dcr.json").unlink()


class FoldersThatLeft(ProjectCase):
    """Later review. An index written by hand, without `sources`: the folders to scan come from
    its entries, and one of them deleted with its documents made `sync` fail for good."""

    def index(self, files: dict, **more) -> None:
        document = {"schema_version": 2, "files": {name: {"path": path, "description": name.upper()} for name, path in files.items()}, **more}
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")
        self.doc("guides/g.md", "# Guide\n")

    def test_its_entries_are_dropped_like_any_other(self):
        self.index({"a": "docs/a.md", "g": "guides/g.md"}, redirects={"both": {"sequence": "a g", "description": "Both"}})
        self.assertTrue(project.sync(self.root)["in_sync"])
        shutil.rmtree(self.root / "guides")
        report = project.sync(self.root)
        self.assertEqual((report["removed"], report["added"], report["broken_redirects"]), (["g"], [], ["@both"]))
        self.assertEqual(sorted(self.manifest()["files"]), ["a"])

    def test_a_folder_named_in_sources_is_still_expected(self):
        self.index({"a": "docs/a.md", "g": "guides/g.md"}, sources=["docs", "guides"])
        shutil.rmtree(self.root / "guides")
        outcome = api.sync_project(self.root)
        self.assertEqual(codes(outcome), [E.IO_ERROR])
        self.assertIn("source folder 'guides' does not exist", outcome.text)

    def test_the_last_folder_gone_is_named(self):
        self.index({"g": "guides/g.md"})
        before = (self.root / "dcr.json").read_bytes()
        shutil.rmtree(self.root / "guides")
        outcome = api.sync_project(self.root)
        self.assertEqual(codes(outcome), [E.IO_ERROR])
        self.assertIn("every indexed document is gone and none was found under: guides;", outcome.text)
        self.assertEqual((self.root / "dcr.json").read_bytes(), before)


class OneReading(ProjectCase):
    """Later review. `sync` read dcr.json twice, and changed the second reading on the strength
    of the first: saved by another program in between, the file gave a traceback."""

    def test_sync_changes_the_bytes_it_checked(self):
        self.doc("docs/a.md", "# Alpha\n")
        project.init(self.root, mcp=False)
        self.doc("docs/b.md", "# Beta\n")
        read = manifest.read_manifest
        readings = []

        def reading(root):
            raw = read(root)
            readings.append(raw)
            (self.root / "dcr.json").write_text("{}", encoding="utf-8")  # what another program saves at that instant
            return raw

        with mock.patch("dcr.project.read_manifest", side_effect=reading):
            report = project.sync(self.root)
        self.assertEqual((report["added"], len(readings)), (["b"], 1))
        self.assertEqual(sorted(self.manifest()["files"]), ["a", "b"])


class BeingReplaced(ProjectCase):
    """What Windows answers at the instant another program replaces a file: simulated, and for real."""

    DELAYS = (0.001, 0.002, 0.005)
    REFUSED = PermissionError(errno.EACCES, "Permission denied")
    ABSENT = FileNotFoundError(errno.ENOENT, "No such file or directory")

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")
        project.init(self.root, mcp=False)

    @contextlib.contextmanager
    def refusing(self, relative, times: int, error: OSError, delays: tuple = DELAYS):
        """The system answers `error` to the first `times` looks at one file, or at each of
        several. Gives the waits made between the looks.

        Only the waits of a reading are replaced: the one `sync` makes before it tries again
        to replace the index is left as it is.
        """
        left: dict = {}
        for name in (relative,) if isinstance(relative, str) else relative:
            target, count = str(self.root / name), [times]
            left[os.path.normcase(os.path.abspath(target))] = left[os.path.normcase(os.path.realpath(target))] = count
        real_stat, real_open = os.stat, open

        def refuse(path) -> None:
            count = left.get(os.path.normcase(os.path.abspath(os.fspath(path)))) if isinstance(path, (str, os.PathLike)) else None
            if count and count[0]:
                count[0] -= 1
                raise error

        def stat(path, *args, **kwargs):
            if error is self.ABSENT:
                refuse(path)
            return real_stat(path, *args, **kwargs)

        def opening(path, *args, **kwargs):
            if error is not self.ABSENT:
                refuse(path)
            return real_open(path, *args, **kwargs)

        waits: list = []
        with mock.patch.object(manifest, "RETRY_DELAYS", delays), mock.patch.object(manifest, "time", SimpleNamespace(sleep=waits.append)):
            with mock.patch("os.stat", side_effect=stat), mock.patch("builtins.open", side_effect=opening):
                yield waits

    @contextlib.contextmanager
    def held(self, relative: str, let_go_at: int = 3):
        """One file held for real the way a program holds it while it replaces it: open, and
        shared with nobody. It is let go at the third wait, or at the one asked for (0: at the
        end only). Gives the waits made."""
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.restype = wintypes.HANDLE
        kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handles = [kernel.CreateFileW(str(self.root / relative), 0x80000000, 0, None, 3, 0, None)]  # read, no sharing, existing file
        self.assertNotIn(handles[0], (None, wintypes.HANDLE(-1).value), ctypes.get_last_error())
        waits: list = []

        def let_go_at_the_third_wait(seconds: float) -> None:
            waits.append(seconds)
            if len(waits) == let_go_at:
                kernel.CloseHandle(handles.pop())

        try:
            # The waits of a reading only: `sync` keeps its own before it replaces the index again.
            with mock.patch.object(manifest, "time", SimpleNamespace(sleep=let_go_at_the_third_wait)):
                yield waits
        finally:
            for handle in handles:
                kernel.CloseHandle(handle)


class IndexBeingReplaced(BeingReplaced):
    """Found while checking the later review. At the instant another program replaces dcr.json,
    Windows refuses to open the file, or does not find it: a command failed on a sound index."""

    def read(self, times: int, error: OSError, delays: tuple = BeingReplaced.DELAYS) -> tuple:
        """The ids read, or the error reported, and the waits between the looks."""
        with self.refusing("dcr.json", times, error, delays) as waits:
            try:
                answer = sorted(load_manifest(self.root).files)
            except DcrError as exc:
                answer = str(exc)
        return answer, waits

    def test_a_refusal_that_passes_is_not_reported(self):
        for error in (self.REFUSED, self.ABSENT):
            for times in (1, 3):
                with self.subTest(error=type(error).__name__, times=times):
                    self.assertEqual(self.read(times, error), (["a"], list(self.DELAYS[:times])))

    def test_a_refusal_that_lasts_is_reported_after_the_last_look(self):
        self.assertEqual(self.read(99, self.REFUSED), ("IO_ERROR: cannot read dcr.json: Permission denied", list(self.DELAYS)))
        self.assertEqual(self.read(99, self.ABSENT), ("IO_ERROR: dcr.json not found in the DCR root", list(self.DELAYS)))

    def test_another_error_is_reported_at_once(self):
        answer = self.read(1, OSError(errno.EIO, "Input/output error"))
        self.assertEqual(answer, ("IO_ERROR: cannot read dcr.json: Input/output error", []))

    def test_no_second_look_where_a_replacement_is_one_step(self):
        self.assertEqual(self.read(1, self.REFUSED, delays=()), ("IO_ERROR: cannot read dcr.json: Permission denied", []))
        self.assertEqual(self.read(1, self.ABSENT, delays=()), ("IO_ERROR: dcr.json not found in the DCR root", []))

    def test_only_windows_is_given_a_second_look(self):
        self.assertEqual(bool(manifest.RETRY_DELAYS), os.name == "nt")
        # A refusal that is a real one must not be held back for long.
        self.assertLess(sum(manifest.RETRY_DELAYS), 0.2)

    @unittest.skipUnless(os.name == "nt", "only Windows refuses to open a file another program holds")
    def test_a_file_held_by_another_program_for_real(self):
        with self.held("dcr.json") as waits:
            files = sorted(load_manifest(self.root).files)
        self.assertEqual((files, waits), (["a"], list(manifest.RETRY_DELAYS[:3])))


class DocumentBeingReplaced(BeingReplaced):
    """The same for a document: an editor that saves by replacing the file made `resolve` fail
    with "Permission denied", and made `sync` set a new document aside."""

    def resolve(self, times: int, error: OSError, delays: tuple = BeingReplaced.DELAYS) -> tuple:
        with self.refusing("docs/a.md", times, error, delays) as waits:
            outcome = api.resolve_context(self.root, "a")
        return outcome.ok, outcome.text, waits

    def test_a_refusal_that_passes_is_not_reported(self):
        for times in (1, 3):
            with self.subTest(times=times):
                ok, text, waits = self.resolve(times, self.REFUSED)
                self.assertEqual((ok, waits), (True, list(self.DELAYS[:times])))
                self.assertIn("# Alpha\n", text)

    def test_a_refusal_that_lasts_is_reported_after_the_last_look(self):
        ok, text, waits = self.resolve(99, self.REFUSED)
        self.assertEqual((ok, waits), (False, list(self.DELAYS)))
        self.assertIn("IO_ERROR: file 'a' cannot be read: Permission denied", text)

    def test_a_document_that_left_is_reported_at_once(self):
        # Unlike the index: looked at again, every document that really left would hold `validate` back.
        ok, text, waits = self.resolve(99, self.ABSENT)
        self.assertEqual((ok, waits), (False, []))
        self.assertIn("IO_ERROR: file 'a' is missing on disk", text)
        ok, text, waits = self.resolve(1, OSError(errno.EIO, "Input/output error"))
        self.assertEqual((ok, waits), (False, []))
        self.assertIn("IO_ERROR: file 'a' cannot be read: Input/output error", text)

    def test_no_second_look_where_a_replacement_is_one_step(self):
        ok, text, waits = self.resolve(1, self.REFUSED, delays=())
        self.assertEqual((ok, waits), (False, []))
        self.assertIn("IO_ERROR: file 'a' cannot be read: Permission denied", text)

    def test_validate_reads_it_the_same_way(self):
        with self.refusing("docs/a.md", 2, self.REFUSED) as waits:
            outcome = api.validate_base(self.root)
        self.assertEqual((outcome.ok, waits), (True, list(self.DELAYS[:2])))

    def test_sync_indexes_a_new_document_refused_for_an_instant(self):
        self.doc("docs/b.md", "# Beta\n")
        with self.refusing("docs/b.md", 2, self.REFUSED) as waits:
            report = project.sync(self.root, check=True)
        self.assertEqual((report["added"], report["skipped"], waits), (["b"], [], list(self.DELAYS[:2])))
        with self.refusing("docs/b.md", 99, self.REFUSED) as waits:
            report = project.sync(self.root, check=True)
        self.assertEqual((report["added"], waits), ([], list(self.DELAYS)))
        self.assertEqual(report["skipped"], [{"path": "docs/b.md", "reason": "Permission denied"}])
        self.assertEqual((report["in_sync"], report["verified"]), (True, False))

    @unittest.skipUnless(os.name == "nt", "only Windows refuses to open a file another program holds")
    def test_a_document_held_by_another_program_for_real(self):
        with self.held("docs/a.md") as waits:
            outcome = api.resolve_context(self.root, "a")
        self.assertEqual((outcome.ok, waits), (True, list(manifest.RETRY_DELAYS[:3])))
        self.assertIn("# Alpha\n", outcome.text)
        self.doc("docs/b.md", "# Beta\n")
        with self.held("docs/b.md") as waits:
            report = project.sync(self.root)
        self.assertEqual((report["added"], report["skipped"], waits), (["b"], [], list(manifest.RETRY_DELAYS[:3])))


class NewDocumentNotRead(BeingReplaced):
    """Third review. `sync --check` answered "in sync", exit code 0, when a new document could
    not be read: the document was only listed among those set aside."""

    def setUp(self):
        super().setUp()
        self.doc("docs/b.md", "# Beta\n")

    def test_a_check_does_not_answer_for_a_document_it_could_not_read(self):
        for error in (self.REFUSED, OSError(errno.EIO, "Input/output error")):
            with self.subTest(error=error.strerror):
                with self.refusing("docs/b.md", 99, error):
                    checked = api.sync_project(self.root, check=True)
                    plain = api.sync_project(self.root)
                self.assertFalse(checked.ok)
                self.assertEqual(codes(checked), [E.IO_ERROR])
                self.assertEqual(
                    checked.text.splitlines(),
                    ["dcr sync | cannot be checked: what is listed below could not be read", f"  skipped docs/b.md ({error.strerror})"],
                )
                self.assertEqual((checked.data["in_sync"], checked.data["verified"], checked.data["added"]), (True, False, []))
                self.assertTrue(plain.ok)  # nothing to write, and nothing hidden: said in the first line
                self.assertEqual(plain.text.splitlines()[0], "dcr sync | in sync, as far as could be read")

    def test_a_document_known_not_to_belong_does_not_fail_the_check(self):
        # Read, and found empty, not text or too large: the index is in sync, and it is known.
        cases = (("", "empty"), ("# Beta\n".encode("utf-16"), "not valid UTF-8"), ("x" * 200_000, "larger than 131072 bytes"))
        for content, reason in cases:
            with self.subTest(reason=reason):
                self.doc("docs/b.md", content)
                checked = api.sync_project(self.root, check=True)
                self.assertTrue(checked.ok)
                self.assertEqual(checked.text, f"dcr sync | in sync\n  skipped docs/b.md ({reason})\n")
                self.assertTrue(checked.data["verified"])

    def test_a_document_that_left_meanwhile_does_not_fail_the_check(self):
        # Listed, then gone before it was read: nothing is left that could not be looked at.
        with self.refusing("docs/b.md", 99, self.ABSENT):
            checked = api.sync_project(self.root, check=True)
        self.assertTrue(checked.ok)
        self.assertEqual(checked.text, "dcr sync | in sync\n  skipped docs/b.md (No such file or directory)\n")
        self.assertTrue(checked.data["verified"])

    @unittest.skipUnless(os.name == "posix", "a document cannot be closed this way on Windows")
    def test_the_exit_code_of_a_check_for_real(self):
        closed = self.root / "docs" / "b.md"
        os.chmod(closed, 0)
        self.addCleanup(os.chmod, closed, 0o644)
        if os.access(closed, os.R_OK):
            self.skipTest("this user may read anywhere")
        done = run_cli("sync", "--check", cwd=self.root)
        self.assertEqual(done.returncode, 1)
        self.assertEqual(
            done.stdout.decode("utf-8").splitlines(),
            ["dcr sync | cannot be checked: what is listed below could not be read", "  skipped docs/b.md (Permission denied)"],
        )

    @unittest.skipUnless(os.name == "nt", "only Windows refuses to open a file another program holds")
    def test_a_document_another_program_keeps_for_real(self):
        with self.held("docs/b.md", let_go_at=0) as waits:
            checked = api.sync_project(self.root, check=True)
        self.assertEqual((checked.ok, codes(checked), waits), (False, [E.IO_ERROR], list(manifest.RETRY_DELAYS)))
        self.assertIn("  skipped docs/b.md (Permission denied)\n", checked.text)
        self.assertEqual(api.sync_project(self.root, check=True).data["added"], ["b"])  # let go: the document is seen


class OneRealRefusal(BeingReplaced):
    """Third review. Every document the system really refused cost the command all its waits:
    ten of them held `validate` back for a second, and a folder closed to this user for much longer."""

    def setUp(self):
        super().setUp()
        self.doc("docs/b.md", "# Beta\n")
        project.sync(self.root)
        self.both = ("docs/a.md", "docs/b.md")

    def test_the_documents_that_follow_are_not_waited_for(self):
        commands = {
            "validate": lambda: api.validate_base(self.root),
            "resolve": lambda: api.resolve_context(self.root, "a b"),
            "plan": lambda: api.plan_context(self.root, "a b"),
        }
        for name, command in commands.items():
            with self.subTest(command=name):
                # Each command is patient again: the one before it ended on a real refusal.
                with self.refusing(self.both, 99, self.REFUSED) as waits:
                    outcome = command()
                self.assertEqual(waits, list(self.DELAYS))
                told = "UNREADABLE (IO_ERROR)" if name == "plan" else "cannot be read: Permission denied"
                self.assertEqual(outcome.text.count(told), 2)

    def test_a_refusal_that_passes_leaves_the_others_their_waits(self):
        with self.refusing(self.both, 2, self.REFUSED) as waits:
            outcome = api.validate_base(self.root)
        self.assertEqual((outcome.ok, waits), (True, [*self.DELAYS[:2], *self.DELAYS[:2]]))

    def test_sync_does_not_wait_for_each_new_document(self):
        new = ("docs/c.md", "docs/d.md")
        for path in new:
            self.doc(path, "# New\n")
        with self.refusing(new, 99, self.REFUSED) as waits:
            report = project.sync(self.root, check=True)
        self.assertEqual(waits, list(self.DELAYS))
        self.assertEqual(report["skipped"], [{"path": path, "reason": "Permission denied"} for path in new])
        self.assertFalse(report["verified"])


def reads_of(name: str):
    """A replacement for `open` and the sizes asked of the files of this name, read as bytes."""
    asked: list = []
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
        named = isinstance(path, (str, os.PathLike)) and isinstance(os.fspath(path), str) and os.fspath(path).endswith(name)
        return Counting(handle) if named and mode == "rb" else handle

    return mock.patch("builtins.open", side_effect=opening), asked


class ReadToTheLimit(ProjectCase):
    """Third review. `init` and `sync` checked the size of a document, then read it whole: a
    file that grew in between, or an enormous .mcp.json, was loaded in memory to its end."""

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")

    def test_a_document_is_never_read_past_the_limit(self):
        patcher, asked = reads_of("a.md")
        with patcher:
            project.init(self.root, mcp=False)
        self.assertEqual(asked, [Limits().max_file_bytes + 1])
        document = self.manifest()
        document["limits"] = {"max_file_bytes": 100}
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")
        for size, skipped in ((100, []), (101, [{"path": "docs/big.md", "reason": "larger than 100 bytes"}])):
            with self.subTest(size=size):
                self.doc("docs/big.md", "x" * size)
                patcher, asked = reads_of("big.md")
                with patcher:
                    report = project.sync(self.root, check=True)
                self.assertEqual((asked, report["skipped"], report["verified"]), ([101], skipped, True))

    def test_an_enormous_server_declaration_is_left_alone(self):
        text = json.dumps({"mcpServers": {"other": {"command": "x" * 100}}})
        (self.root / ".mcp.json").write_text(text, encoding="utf-8")
        patcher, asked = reads_of(".mcp.json")
        with patcher, mock.patch("dcr.project.MAX_MANIFEST_BYTES", len(text) - 1):
            report = project.init(self.root)
        self.assertEqual((report["mcp"], asked), (f"left alone (larger than {len(text) - 1} bytes)", [len(text)]))
        self.assertEqual((self.root / ".mcp.json").read_text(encoding="utf-8"), text)
        (self.root / "dcr.json").unlink()
        with mock.patch("dcr.project.MAX_MANIFEST_BYTES", len(text)):  # at the limit it is read, and completed
            self.assertEqual(project.init(self.root)["mcp"], "server declared")
        self.assertEqual(sorted(json.loads((self.root / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]), ["dcr", "other"])


class ReadOnce(ProjectCase):
    """Third review. When a document had left, `sync` read each new one twice: once to
    recognise a renamed document, once more to index it."""

    def test_a_new_document_is_read_once(self):
        self.doc("docs/a.md", "# Alpha\n")
        self.doc("docs/b.md", "# Beta\n")
        project.init(self.root, mcp=False)
        (self.root / "docs" / "b.md").unlink()
        self.doc("docs/c.md", "# Gamma\n")
        patcher, asked = reads_of("c.md")
        with patcher:
            report = project.sync(self.root)
        self.assertEqual((report["removed"], report["added"], len(asked)), (["b"], ["c"], 1))


class OutOfDate(ProjectCase):
    """Third review. `sync --check --json` answered "error" with an empty list of errors when
    the index was only out of date: an answer that says "error" says which one."""

    def test_an_error_says_which_one(self):
        self.doc("docs/a.md", "# Alpha\n")
        self.doc("docs/b.md", "# Beta\n")
        project.init(self.root, mcp=False)
        self.assertNotIn("errors", api.sync_project(self.root, check=True).data)
        (self.root / "docs" / "b.md").unlink()
        self.doc("docs/c.md", "# Gamma\n")
        self.doc("docs/d.md", "# Delta\n")
        log = self.root.parent / "calls.jsonl"
        with mock.patch.dict(os.environ, {"DCR_LOG": str(log)}):
            outcome = api.sync_project(self.root, check=True)
        self.assertEqual((outcome.ok, outcome.data["status"], codes(outcome)), (False, "error", [E.INDEX_OUT_OF_DATE]))
        message = outcome.data["errors"][0]["message"]
        self.assertTrue(message.startswith("the index is out of date (2 to add, 1 to remove, 0 moved): run `"), message)
        self.assertTrue(message.endswith(" sync`"), message)
        self.assertEqual(json.loads(log.read_text(encoding="utf-8"))["codes"], [E.INDEX_OUT_OF_DATE])
        done = run_cli("sync", "--check", "--json", cwd=self.root)
        self.assertEqual(done.returncode, 1)
        self.assertEqual([error["code"] for error in json.loads(done.stdout.decode("utf-8"))["errors"]], ["INDEX_OUT_OF_DATE"])
        written = api.sync_project(self.root)
        self.assertEqual((written.ok, written.data["status"], "errors" in written.data), (True, "success", False))


class NextSteps(ProjectCase):
    """Third review. `init` told to approve the 'dcr' server in Claude Code when it had not
    declared it, and nothing declared it afterwards: `init` is refused once the index is there."""

    APPROVE = "reopen the project in Claude Code and approve the 'dcr' server"

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")

    def steps(self, **options) -> list[str]:
        lines = api.init_project(self.root, **options).text.splitlines()
        return lines[lines.index("next:") + 1:]

    def test_a_declared_server_is_to_approve(self):
        steps = self.steps()
        self.assertEqual(steps[0], f"  1. {self.APPROVE}")
        self.assertEqual([step[:5] for step in steps], ["  1. ", "  2. ", "  3. "])
        (self.root / "dcr.json").unlink()  # .mcp.json stays: it already declares the server
        self.assertEqual(self.steps()[0], f"  1. {self.APPROVE}")

    def test_a_server_that_was_not_declared_is_to_declare_by_hand(self):
        (self.root / ".mcp.json").write_text("{broken", encoding="utf-8")
        steps = self.steps()
        before, after = "  1. declare the server by hand: add ", f' under "mcpServers" in .mcp.json, then {self.APPROVE}'
        self.assertTrue(steps[0].startswith(before) and steps[0].endswith(after), steps[0])
        # What is to add is given whole, as the file takes it.
        self.assertEqual(json.loads("{" + steps[0][len(before):-len(after)] + "}"), {"dcr": project.server_entry()})
        self.assertEqual([step[:5] for step in steps], ["  1. ", "  2. ", "  3. "])

    def test_nothing_is_said_of_a_server_that_was_not_asked_for(self):
        steps = self.steps(mcp=False)
        self.assertEqual(len(steps), 2)
        self.assertTrue(steps[0].startswith("  1. ask Claude to improve the descriptions"), steps[0])
        self.assertTrue(steps[1].startswith("  2. run `"), steps[1])
        self.assertNotIn("server", "".join(steps))


class KeysOnOneLine(ProjectCase):
    """Third review. A key is written by hand like any value: one that held a line break cut a
    message in two, and could add to a report a line that was never part of it."""

    FORGED = "x\ndcr validate | valid | 9 files | 0 redirects | 0 errors | 0 warnings"
    MARK = chr(0xFFFD)

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")
        project.init(self.root, mcp=False)
        self.sound = self.manifest()

    def validated(self, **changes) -> api.Outcome:
        (self.root / "dcr.json").write_text(json.dumps({**self.sound, **changes}), encoding="utf-8")
        return api.validate_base(self.root)

    def test_an_unknown_key(self):
        shown = self.FORGED.replace("\n", self.MARK)
        cases = {
            "index": ({self.FORGED: 1}, f"unknown key(s): {shown}"),
            "file": ({"files": {"a": {**self.sound["files"]["a"], self.FORGED: 1}}}, f"file 'a': unknown key(s): {shown}"),
            "limits": ({"limits": {self.FORGED: 1}}, f"limits: unknown key(s): {shown}"),
            "redirect": ({"redirects": {"all": {"sequence": "a", "description": "All", self.FORGED: 1}}}, f"redirect @all: unknown key(s): {shown}"),
        }
        for place, (changes, said) in cases.items():
            with self.subTest(place=place):
                lines = self.validated(**changes).text.splitlines()
                self.assertEqual(lines, [f"dcr error | INVALID_MANIFEST: {said}", "dcr validate | invalid | 1 errors | 0 warnings"])

    def test_the_name_of_a_group(self):
        outcome = self.validated(groups={"gone\nfolder": "A group"})
        warning = f"dcr warning | INVALID_MANIFEST: group 'gone{self.MARK}folder' is described but matches no folder of documents (groups: .)"
        self.assertEqual(outcome.text.splitlines(), [warning, "dcr validate | valid | 1 files | 0 redirects | 0 errors | 1 warnings"])
        self.assertEqual(outcome.data["warnings"][0]["resource_id"], "gone\nfolder")  # the typed answer keeps the name as written
        lines = self.validated(groups={"gone\nfolder": ""}).text.splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith(f"dcr error | INVALID_MANIFEST: group 'gone{self.MARK}folder': a non-empty 'description'"), lines[0])


class ControlInDescription(ProjectCase):
    """Third review. A description could hold the characters that command a terminal (an
    escape, a backspace), and `catalog` wrote them as they were: a title could erase the screen."""

    ESCAPE = chr(27)
    ODD = (chr(27), chr(8), chr(0), chr(0x7F), chr(0x9B))

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")

    def test_the_manifest_refuses_them(self):
        project.init(self.root, mcp=False)
        sound = self.manifest()
        for odd in self.ODD:
            text = f"Al{odd}pha"
            places = {
                "file": {"files": {"a": {"path": "docs/a.md", "description": text}}},
                "redirect": {"redirects": {"all": {"sequence": "a", "description": text}}},
                "group": {"groups": {".": text}},
            }
            for place, changes in places.items():
                with self.subTest(code=ord(odd), place=place):
                    (self.root / "dcr.json").write_text(json.dumps({**sound, **changes}), encoding="utf-8")
                    outcome = api.catalog(self.root)
                    self.assertEqual(codes(outcome), [E.INVALID_MANIFEST])
                    self.assertIn("'description' must not contain a control character (an escape, a backspace...)", outcome.text)
                    self.assertNotIn(odd, outcome.text)

    def test_a_tab_is_still_accepted(self):
        project.init(self.root, mcp=False)
        document = self.manifest()
        document["files"]["a"]["description"] = "Alpha\tand beta"
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")
        self.assertTrue(api.validate_base(self.root).ok)

    def test_a_description_taken_from_a_document_holds_none(self):
        self.doc("docs/a.md", f"# Alpha{self.ESCAPE}[2J{self.ESCAPE}[1;1Hhidden{chr(8)}\n")
        self.doc("docs/b.md", f"---\ntitle: One {chr(0x9B)} two{chr(0)}\n---\n\nBody.\n")
        self.doc("docs/c.md", f"{self.ESCAPE}{chr(0x7F)}\n")  # nothing is left of this one: the name of the file is used
        report = project.init(self.root, mcp=False)
        self.assertEqual((report["indexed"], report["skipped"]), (3, []))
        described = {entry["path"]: entry["description"] for entry in self.manifest()["files"].values()}
        self.assertEqual(described, {"docs/a.md": "Alpha[2J[1;1Hhidden", "docs/b.md": "One two", "docs/c.md": "c"})
        self.assertTrue(api.validate_base(self.root).ok)
        listed = api.catalog(self.root, api.ALL_GROUPS).text
        self.assertFalse([odd for odd in self.ODD if odd in listed])


class HardLinks(ProjectCase):
    """Third review. An index that has a second name on the disk (a hard link) was replaced by
    a new file: the other name kept the old content, and nothing said that the two had parted."""

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")
        self.elsewhere = self.root.parent / "shared"
        self.elsewhere.mkdir()

    def second_name(self, name: str) -> Path:
        other = self.elsewhere / name
        try:
            os.link(self.root / name, other)
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("no hard link on this disk")
        return other

    def test_an_index_with_a_second_name_is_left_as_it_is(self):
        project.init(self.root, mcp=False)
        other = self.second_name("dcr.json")
        before = other.read_bytes()
        self.assertEqual(api.sync_project(self.root).text, "dcr sync | in sync\n")  # nothing to write: nothing to refuse
        self.doc("docs/b.md", "# Beta\n")
        outcome = api.sync_project(self.root)
        self.assertEqual(codes(outcome), [E.IO_ERROR])
        self.assertIn("dcr.json has another name on this disk (a hard link) and is left as it is: replacing it would", outcome.text)
        self.assertEqual(((self.root / "dcr.json").read_bytes(), other.read_bytes()), (before, before))
        self.assertTrue(os.path.samefile(self.root / "dcr.json", other))
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ["dcr.json", "docs"])  # no temporary file left
        other.unlink()  # one name again: the index is written
        self.assertEqual(project.sync(self.root)["added"], ["b"])

    def test_a_server_declaration_with_a_second_name(self):
        text = '{"mcpServers": {}}'
        (self.root / ".mcp.json").write_text(text, encoding="utf-8")
        other = self.second_name(".mcp.json")
        report = project.init(self.root)
        self.assertEqual(report["mcp"], "left alone (a hard link, the same file under another name: declare the server by hand)")
        self.assertEqual(((self.root / ".mcp.json").read_text(encoding="utf-8"), other.read_text(encoding="utf-8")), (text, text))
        self.assertTrue(os.path.samefile(self.root / ".mcp.json", other))
        self.assertTrue(api.validate_base(self.root).ok)  # the index is there: only the declaration is missing


class MovesHeldToTheRules(ProjectCase):
    """Fourth review. What `sync` did with a document it took for a moved one, and with the id
    of one it removed, was checked by nothing."""

    def setUp(self):
        super().setUp()
        self.doc("docs/a/guide.md", "# Guide\n")
        self.doc("docs/a/plain.md", "# Plain\n")
        self.doc("docs/other.md", "# Other\n")
        project.init(self.root, mcp=False)
        document = self.manifest()
        document["files"]["plain"]["description"] = "Written by hand"
        document["redirects"] = {"start": {"sequence": "guide other", "description": "Start"}}
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")

    def test_the_id_a_redirect_names_is_not_given_to_another_document(self):
        # `@start` then loaded the new document, and `validate` answered "valid".
        (self.root / "docs" / "a" / "guide.md").unlink()
        self.doc("docs/b/guide.md", "# Unrelated B\n")
        self.doc("docs/c/guide.md", "# Unrelated C\n")
        report = project.sync(self.root)
        self.assertEqual((report["removed"], report["moved"], report["broken_redirects"]), (["guide"], [], ["@start"]))
        self.assertEqual(report["added"], ["b-guide", "c-guide"])
        self.assertNotIn("guide", self.manifest()["files"])
        self.assertFalse(api.validate_base(self.root).ok)  # the redirect is broken, and seen to be

    def test_a_document_that_changed_place_must_be_one_that_can_be_indexed(self):
        # Too large at its new place: `sync` wrote an index that `validate` refused.
        (self.root / "docs" / "a" / "plain.md").unlink()
        self.doc("docs/y/plain.md", "# Big\n" + "x" * 200_000)
        report = project.sync(self.root)
        self.assertEqual((report["moved"], report["removed"], report["added"]), ([], ["plain"], []))
        self.assertIn({"path": "docs/y/plain.md", "reason": "larger than 131072 bytes"}, report["skipped"])
        self.assertEqual(report["removed_entries"][0]["description"], "Written by hand")  # in view, to be copied back
        self.assertTrue(report["verified"])
        self.assertTrue(api.validate_base(self.root).ok)

    def test_one_that_needs_more_than_an_answer_holds(self):
        document = self.manifest()
        document["limits"] = {"max_context_bytes": 2000}
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")
        (self.root / "docs" / "a" / "plain.md").unlink()
        self.doc("docs/y/plain.md", "# Big\n" + "x" * 3000)
        report = project.sync(self.root)
        self.assertEqual((report["moved"], report["removed"]), ([], ["plain"]))
        self.assertIn("once resolved (limit 2000)", report["skipped"][0]["reason"])
        self.assertTrue(api.validate_base(self.root).ok)

    def test_one_the_system_does_not_let_us_read_keeps_its_entry(self):
        os.makedirs(self.root / "docs" / "y")
        os.rename(self.root / "docs" / "a" / "plain.md", self.root / "docs" / "y" / "plain.md")
        before = (self.root / "dcr.json").read_bytes()
        real = project._read

        def read(root, path, limits, patience):
            return (None, "Permission denied", True) if path == "docs/y/plain.md" else real(root, path, limits, patience)

        with mock.patch.object(project, "_read", side_effect=read):
            report = project.sync(self.root)
            outcome = api.sync_project(self.root, check=True)
        self.assertEqual((report["moved"], report["removed"], report["added"]), ([], [], []))
        self.assertEqual((report["in_sync"], report["verified"]), (True, False))
        self.assertIn({"path": "docs/y/plain.md", "reason": "Permission denied"}, report["skipped"])
        self.assertEqual((self.root / "dcr.json").read_bytes(), before)
        self.assertEqual(codes(outcome), [E.IO_ERROR])
        self.assertEqual(project.sync(self.root)["moved"], [{"id": "plain", "from": "docs/a/plain.md", "to": "docs/y/plain.md"}])

    def test_a_new_place_that_is_the_path_of_another_entry_except_for_case(self):
        # On a disk that tells case apart, `sync` failed on every run: the manifest it built
        # had two entries for what is one path elsewhere.
        entry = load_manifest(self.root).files["plain"]
        with mock.patch.object(project, "_changes", return_value=({"plain": "docs/OTHER.md"}, [], [], [], {"plain"})):
            report = project.sync(self.root)
        self.assertEqual((report["moved"], report["removed"], report["moved_by_name"]), ([], [entry.id], []))
        self.assertIn({"path": "docs/OTHER.md", "reason": "same path as another document except for case"}, report["skipped"])
        self.assertTrue(api.validate_base(self.root).ok)

    def test_a_move_known_by_the_file_name_alone_is_said_to_be(self):
        # Two README.md may be two documents: the description of one went to the other without a word.
        os.makedirs(self.root / "docs" / "b")
        os.rename(self.root / "docs" / "a" / "plain.md", self.root / "docs" / "b" / "plain.md")
        os.rename(self.root / "docs" / "other.md", self.root / "docs" / "Other.md")
        outcome = api.sync_project(self.root)
        self.assertEqual(outcome.data["moved_by_name"], ["plain"])
        self.assertIn(
            "  moved plain: docs/a/plain.md -> docs/b/plain.md (same file name, nothing else compared: check that it is the same document)\n",
            outcome.text,
        )
        self.assertIn("  moved other: docs/other.md -> docs/Other.md\n", outcome.text)  # one file: nothing to check


class DescriptionFromADocument(unittest.TestCase):
    """Fourth review. What `init` took for the title of a document."""

    def test_a_text_written_on_the_lines_that_follow(self):
        # The description was the sign itself: `>`.
        text = "---\ndescription: >\n  A long folded\n  text\ntitle: Real title\n---\n# Heading\n"
        self.assertEqual(project.describe(text, "doc"), "A long folded text")
        self.assertEqual(project.describe("---\ndescription: |-\n\n  Kept as\n  written\n---\n", "doc"), "Kept as written")
        self.assertEqual(project.describe("---\ndescription: >\ntitle: Real title\n---\n# Heading\n", "doc"), "Real title")
        self.assertEqual(project.describe("---\ntitle: |\n---\n# Heading\n", "doc"), "Heading")
        self.assertEqual(project.describe("---\ndescription: > 5 users\n---\n", "doc"), "> 5 users")  # a text, not a sign

    def test_a_rule_at_the_top_is_not_front_matter(self):
        text = "---\n\nSome intro\n\nTitle: not front matter\n\n# Real heading\n"
        self.assertEqual(project.describe(text, "doc"), "Real heading")
        self.assertEqual(project.describe("---\ntitle: Closed by dots\n...\n# Heading\n", "doc"), "Closed by dots")

    def test_a_comment_in_a_block_of_code_is_not_a_title(self):
        tick = "`" * 3
        self.assertEqual(project.describe(f"{tick}bash\n# install deps\n{tick}\n# Guide\n", "doc"), "Guide")
        self.assertEqual(project.describe("~~~~\n# one\n~~~\n# still code\n~~~~\n# Guide\n", "doc"), "Guide")
        self.assertEqual(project.describe(f"{tick}\n# one\n~~~\n# still code\n{tick}\n## Guide\n", "doc"), "Guide")
        self.assertEqual(project.describe(f"# Before\n{tick}\n# one\n{tick}\n", "doc"), "Before")

    def test_closing_hashes_are_dropped_and_no_other(self):
        self.assertEqual(project.describe("# C#\n", "doc"), "C#")
        self.assertEqual(project.describe("# Title ##\n", "doc"), "Title")
        self.assertEqual(project.describe("## F# and C# ##\n", "doc"), "F# and C#")


class ProgramsOfTheCurrentFolder(ProjectCase):
    """Fourth review. Windows looks for a program in the current folder first: a `dcr.cmd` that
    came with a project was run, with the rights of the user, to ask its version."""

    def program(self, folder: Path, name: str, line: str) -> None:
        if os.name == "nt":
            (folder / (name + ".cmd")).write_text(f"@echo off\r\n{line}\r\n", encoding="ascii")
        else:
            (folder / name).write_text(f"#!/bin/sh\n{line}\n", encoding="ascii")
            os.chmod(folder / name, 0o755)

    def test_a_program_found_in_the_current_folder_is_not_one_of_ours(self):
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        self.addCleanup(project._is_this_tool.cache_clear)
        project._is_this_tool.cache_clear()
        marker = self.root / "ran.txt"
        self.program(self.root, "dcr", f"echo ran > \"{marker}\"\necho dcr {project.__version__}".replace("\n", "\r\n" if os.name == "nt" else "\n"))
        with mock.patch.dict(os.environ, {"PATH": str(self.root) + os.pathsep + os.environ.get("PATH", "")}):
            os.chdir(self.root)
            self.assertIsNotNone(shutil.which("dcr"))  # the system would start it
            self.assertIsNone(project._which("dcr"))
            self.assertFalse(project._dcr_on_path())
            self.assertNotEqual(project.command_name(), "dcr")
            self.assertNotEqual(project.server_entry()["command"], "dcr")
            self.assertFalse(marker.exists())  # and it was not run
            os.chdir(here)
            # From another folder it is a program of the PATH like any other.
            self.assertEqual(os.path.normcase(os.path.dirname(project._which("dcr"))), os.path.normcase(str(self.root)))
            self.assertTrue(project._dcr_on_path())

    def test_git_is_not_taken_from_the_current_folder_either(self):
        with mock.patch("dcr.project.shutil.which", return_value=os.path.join(os.getcwd(), "git.cmd")):
            with mock.patch("dcr.project.subprocess.run") as started:
                self.assertIsNone(project._last_committed(self.root, "docs/a.md"))
            self.assertEqual(started.call_count, 0)  # not even tried
            self.assertIsNone(project._which("py"))


class ServerOfThisCopy(unittest.TestCase):
    """Fourth review. Run from the sources while an older copy was installed, `init` declared a
    server that started the installed one."""

    def entry(self, installed) -> dict:
        found = SimpleNamespace(locate_file=lambda name: os.path.join(installed, name))
        with mock.patch("dcr.project.shutil.which", return_value=None):
            if installed is None:
                error = project.importlib.metadata.PackageNotFoundError("dcr-context-resolver")
                with mock.patch("dcr.project.importlib.metadata.distribution", side_effect=error):
                    return project.server_entry()
            with mock.patch("dcr.project.importlib.metadata.distribution", return_value=found):
                return project.server_entry()

    def test_the_interpreter_is_pointed_at_the_code_that_runs(self):
        sources = {"PYTHONPATH": str(PROJECT)}
        self.assertEqual(self.entry(None).get("env"), sources)
        self.assertEqual(self.entry(os.path.join(str(PROJECT.parent), "site-packages")).get("env"), sources)  # another copy
        self.assertNotIn("env", self.entry(str(PROJECT)))  # the installed copy is the one that runs


class Sources(unittest.TestCase):
    """15. An invisible character written as itself in the code cannot be reviewed."""

    def test_no_invisible_character_in_the_code(self):
        files = [*(PROJECT / "dcr").rglob("*.py"), *(PROJECT / "tests").rglob("*.py"), *(PROJECT / "experiment").glob("*.py")]
        self.assertGreater(len(files), 20)
        for path in sorted(files):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                odd = sorted({f"U+{ord(char):04X}" for char in line if char not in " \t" and unicodedata.category(char) in ("Cc", "Cf", "Cn", "Co", "Zs")})
                self.assertEqual(odd, [], f"{path.relative_to(PROJECT)}:{number}")


if __name__ == "__main__":
    unittest.main()
