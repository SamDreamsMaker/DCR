"""Putting DCR to work in a project: init, sync, and finding the project from anywhere inside it."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dcr import api, project
from dcr import errors as E
from dcr.__main__ import find_root
from dcr.errors import DcrError
from dcr.manifest import load_manifest

from .support import PROJECT, clean_env, run_cli


class ProjectCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "my project"  # a space in the path, as on a real machine
        self.root.mkdir()

    def doc(self, relative: str, content: str | bytes = "# Title\n\nBody.\n") -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
        return path

    def manifest(self) -> dict:
        return json.loads((self.root / "dcr.json").read_text(encoding="utf-8"))


class Init(ProjectCase):
    def test_indexes_the_docs_folder_and_declares_the_server(self):
        self.doc("docs/architecture.md", "# Architecture rules\n\nText.\n")
        self.doc("docs/ops/deploy.md", "# Deployment\n")
        self.doc("README.md", "# Readme\n")
        report = project.init(self.root)
        self.assertEqual(report["sources"], ["docs"])
        self.assertEqual(report["indexed"], 2)
        self.assertEqual(self.manifest()["files"], {
            "architecture": {"path": "docs/architecture.md", "description": "Architecture rules"},
            "deploy": {"path": "docs/ops/deploy.md", "description": "Deployment"},
        })
        self.assertEqual(self.manifest()["redirects"], {})
        self.assertTrue(api.validate_base(self.root).ok)
        server = json.loads((self.root / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["dcr"]
        self.assertEqual(server["args"][-1], "mcp")
        self.assertTrue(server["command"])

    def test_indexes_the_whole_project_when_there_is_no_docs_folder(self):
        self.doc("README.md", "# Readme\n")
        self.doc("guide/setup.md", "# Setup\n")
        self.doc("node_modules/pkg/readme.md", "# Dependency\n")
        self.doc(".hidden/notes.md", "# Hidden\n")
        self.doc("src/main.py", "print('x')\n")
        report = project.init(self.root)
        self.assertEqual(report["sources"], ["."])
        self.assertEqual(sorted(entry["path"] for entry in self.manifest()["files"].values()), ["README.md", "guide/setup.md"])

    def test_explicit_folders(self):
        self.doc("docs/a.md")
        self.doc("specs/b.md")
        self.doc("notes/c.md")
        project.init(self.root, ["specs", "notes\\"])
        self.assertEqual(self.manifest()["sources"], ["specs", "notes"])
        self.assertEqual(sorted(self.manifest()["files"]), ["b", "c"])
        with self.assertRaises(DcrError):
            project.init(self.root / "elsewhere", ["missing"])

    def test_ids_are_plain_and_unique(self):
        self.doc("docs/Règles Backend (v2).md")
        self.doc("docs/api/README.md")
        self.doc("docs/ops/README.md")
        self.doc("docs/ops/deep/README.md")
        self.doc("docs/---.md")
        project.init(self.root)
        self.assertEqual(sorted(self.manifest()["files"]), ["deep-readme", "doc", "ops-readme", "readme", "regles-backend-v2"])
        self.assertEqual(self.manifest()["files"]["readme"]["path"], "docs/api/README.md")
        load_manifest(self.root)

    def test_very_long_names_still_give_valid_distinct_ids(self):
        long_name = "a" * 80
        self.doc(f"docs/x/{long_name}.md")
        self.doc(f"docs/y/{long_name}.md")
        project.init(self.root)
        ids = sorted(self.manifest()["files"])
        self.assertEqual(len(ids), 2)
        self.assertTrue(all(len(doc_id) <= 48 for doc_id in ids))
        load_manifest(self.root)

    def test_description_comes_from_front_matter_then_heading_then_first_line(self):
        cases = {
            "front": "---\ntitle: The title\ndescription: \"What it is for\"\n---\n# Heading\n",
            "title": "---\ntitle: Only a title\n---\ntext\n",
            "heading": "intro line\n\n## The `real` *heading* ##\n",
            "line": "> just a first line\nmore\n",
            "bom": "\ufeff# With a BOM\n",
            "long": "# " + "x" * 300 + "\n",
        }
        for name, text in cases.items():
            self.doc(f"docs/{name}.md", text)
        project.init(self.root)
        got = {doc_id: entry["description"] for doc_id, entry in self.manifest()["files"].items()}
        self.assertEqual(got["front"], "What it is for")
        self.assertEqual(got["title"], "Only a title")
        self.assertEqual(got["heading"], "The real heading")
        self.assertEqual(got["line"], "just a first line")
        self.assertEqual(got["bom"], "With a BOM")
        self.assertEqual(len(got["long"]), 200)
        self.assertTrue(got["long"].endswith("…"))

    def test_unusable_documents_are_skipped_and_named(self):
        self.doc("docs/good.md")
        self.doc("docs/empty.md", "  \n")
        self.doc("docs/binary.md", b"\xff\xfe\x00")
        self.doc("docs/huge.md", "x" * 140_000)
        report = project.init(self.root)
        self.assertEqual(sorted(self.manifest()["files"]), ["good"])
        self.assertEqual({item["path"]: item["reason"] for item in report["skipped"]}, {
            "docs/binary.md": "not valid UTF-8",
            "docs/empty.md": "empty",
            "docs/huge.md": "larger than 131072 bytes",
        })
        self.assertTrue(api.validate_base(self.root).ok)

    def test_refuses_to_overwrite_and_to_create_an_empty_index(self):
        self.doc("docs/a.md")
        project.init(self.root)
        before = (self.root / "dcr.json").read_bytes()
        with self.assertRaises(DcrError) as caught:
            project.init(self.root)
        self.assertIn(" sync` to update it", str(caught.exception))
        self.assertEqual((self.root / "dcr.json").read_bytes(), before)
        empty = self.root / "sub"
        empty.mkdir()
        with self.assertRaises(DcrError) as caught:
            project.init(empty)
        self.assertEqual(caught.exception.codes, [E.IO_ERROR])
        self.assertFalse((empty / "dcr.json").exists())

    def test_existing_mcp_config_is_respected(self):
        self.doc("docs/a.md")
        other = {"mcpServers": {"other": {"command": "x"}}, "kept": True}
        (self.root / ".mcp.json").write_text(json.dumps(other), encoding="utf-8")
        self.assertEqual(project.init(self.root)["mcp"], "server declared")
        merged = json.loads((self.root / ".mcp.json").read_text(encoding="utf-8"))
        self.assertEqual(merged["mcpServers"]["other"], {"command": "x"})
        self.assertTrue(merged["kept"])
        self.assertIn("dcr", merged["mcpServers"])
        merged["mcpServers"]["dcr"] = {"command": "mine"}
        (self.root / ".mcp.json").write_text(json.dumps(merged), encoding="utf-8")
        self.assertEqual(project.register_server(self.root), "already declares the server")
        self.assertEqual(json.loads((self.root / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["dcr"], {"command": "mine"})
        (self.root / ".mcp.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(project.register_server(self.root), "left alone (not valid JSON)")
        self.assertEqual((self.root / ".mcp.json").read_text(encoding="utf-8"), "{broken")

    def test_dry_run_reports_and_writes_nothing(self):
        self.doc("docs/a.md")
        self.doc("docs/empty.md", "")
        report = project.init(self.root, dry_run=True)
        self.assertEqual((report["indexed"], len(report["skipped"]), report["mcp"]), (1, 1, "not written"))
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ["docs"])
        done = run_cli("init", "--dry-run", cwd=self.root)
        self.assertEqual(done.returncode, 0)
        self.assertIn("dry run, nothing written", done.stdout.decode("utf-8"))
        self.assertIn("1 documents would be indexed", done.stdout.decode("utf-8"))
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ["docs"])
        project.init(self.root)  # and a dry run does not prevent the real one
        self.assertTrue((self.root / "dcr.json").exists())

    def test_mcp_config_is_optional(self):
        self.doc("docs/a.md")
        self.assertEqual(project.init(self.root, mcp=False)["mcp"], "not requested")
        self.assertFalse((self.root / ".mcp.json").exists())


class Sync(ProjectCase):
    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")
        self.doc("docs/b.md", "# Beta\n")
        project.init(self.root, mcp=False)
        document = self.manifest()
        document["files"]["a"]["description"] = "Written by hand"
        document["redirects"] = {"both": {"sequence": "a b", "description": "Both"}}
        document["groups"] = {".": "Everything"}
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")

    def test_nothing_to_do_writes_nothing(self):
        before = (self.root / "dcr.json").read_bytes()
        report = project.sync(self.root)
        self.assertTrue(report["in_sync"])
        self.assertFalse(report["written"])
        self.assertEqual((self.root / "dcr.json").read_bytes(), before)

    def test_new_document_is_added_and_hand_written_content_is_kept(self):
        self.doc("docs/sub/c.md", "# Gamma\n")
        report = project.sync(self.root)
        self.assertEqual(report["added"], ["c"])
        document = self.manifest()
        self.assertEqual(document["files"]["c"], {"path": "docs/sub/c.md", "description": "Gamma"})
        self.assertEqual(document["files"]["a"]["description"], "Written by hand")
        self.assertEqual(document["redirects"]["both"]["sequence"], "a b")
        self.assertEqual(list(document["files"]), ["a", "b", "c"])
        self.assertTrue(project.sync(self.root)["in_sync"])

    def test_new_id_never_takes_an_existing_one(self):
        self.doc("docs/other/a.md", "# Another alpha\n")
        self.assertEqual(project.sync(self.root)["added"], ["other-a"])
        self.assertEqual(self.manifest()["files"]["a"]["path"], "docs/a.md")

    def test_missing_document_is_dropped_and_broken_redirects_are_named(self):
        (self.root / "docs" / "b.md").unlink()
        report = project.sync(self.root)
        self.assertEqual(report["removed"], ["b"])
        self.assertEqual(report["broken_redirects"], ["@both"])
        self.assertNotIn("b", self.manifest()["files"])
        self.assertEqual(self.manifest()["redirects"]["both"]["sequence"], "a b")  # reported, not rewritten
        self.assertFalse(api.validate_base(self.root).ok)  # and validate says so

    def test_check_mode_reports_without_writing(self):
        self.doc("docs/c.md", "# Gamma\n")
        before = (self.root / "dcr.json").read_bytes()
        report = project.sync(self.root, check=True)
        self.assertEqual((report["added"], report["in_sync"], report["written"]), (["c"], False, False))
        self.assertEqual((self.root / "dcr.json").read_bytes(), before)
        outcome = api.sync_project(self.root, check=True)
        self.assertFalse(outcome.ok)
        self.assertIn("out of date, nothing written", outcome.text)

    def test_hand_written_manifest_without_sources(self):
        document = self.manifest()
        del document["sources"]
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")
        self.doc("docs/c.md", "# Gamma\n")
        self.doc("elsewhere/d.md", "# Delta\n")
        self.assertEqual(project.sync(self.root)["added"], ["c"])
        # Nothing the author did not write is added: declaring a source would rename the groups.
        self.assertNotIn("sources", self.manifest())

    def test_invalid_manifest_is_never_touched(self):
        (self.root / "dcr.json").write_text("{", encoding="utf-8")
        with self.assertRaises(DcrError):
            project.sync(self.root)
        self.assertEqual((self.root / "dcr.json").read_text(encoding="utf-8"), "{")

    def test_sources_key_is_validated(self):
        document = self.manifest()
        for bad in ("docs", ["../outside"], ["C:/x"], [3], [""]):
            with self.subTest(sources=bad):
                document["sources"] = bad
                (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")
                with self.assertRaises(DcrError) as caught:
                    load_manifest(self.root)
                self.assertEqual(caught.exception.codes, [E.INVALID_MANIFEST])
        document["sources"] = [".", "docs/sub"]
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")
        load_manifest(self.root)


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class RenamedDocuments(ProjectCase):
    """A renamed document keeps its entry when git still holds what the old file contained."""

    # Windows line endings and no final newline: what git stores is compared after the
    # normalisation `resolve` applies, not byte for byte.
    ALPHA = "# Alpha\r\n\r\nRules of payment."

    def setUp(self):
        super().setUp()
        self.old = self.doc("docs/README.md", self.ALPHA)
        self.new = self.root / "docs" / "payment.md"
        self.doc("docs/b.md", "# Beta\n")
        self.git("init", "-q")
        self.commit("documents")
        project.init(self.root, mcp=False)
        document = self.manifest()
        document["files"]["readme"]["description"] = "Written by hand"
        document["redirects"] = {"both": {"sequence": "readme b", "description": "Both"}}
        (self.root / "dcr.json").write_text(json.dumps(document), encoding="utf-8")

    def git(self, *args: str) -> None:
        # A repository of its own, away from the settings of the person running the tests.
        env = {
            **os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
        }
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, env=env)

    def commit(self, message: str) -> None:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def followed(self) -> None:
        report = project.sync(self.root)
        self.assertEqual((report["added"], report["removed"], report["broken_redirects"]), ([], [], []))
        self.assertEqual(report["moved"], [{"id": "readme", "from": "docs/README.md", "to": "docs/payment.md"}])
        self.assertEqual(self.manifest()["files"]["readme"], {"path": "docs/payment.md", "description": "Written by hand"})
        self.assertIn("Rules of payment.", api.resolve_context(self.root, "@both").text)
        self.assertTrue(project.sync(self.root)["in_sync"])

    def dropped(self, added: list[str]) -> None:
        report = project.sync(self.root)
        self.assertEqual((report["moved"], report["removed"], report["added"]), ([], ["readme"], added))
        self.assertEqual(report["removed_entries"][0]["description"], "Written by hand")
        self.assertEqual(report["broken_redirects"], ["@both"])

    def test_renamed_since_the_last_commit(self):
        os.rename(self.old, self.new)
        self.followed()

    def test_rename_already_committed(self):
        os.rename(self.old, self.new)
        self.commit("rename")
        self.followed()

    def test_line_endings_and_final_newline_do_not_matter(self):
        self.old.unlink()
        self.new.write_bytes(b"# Alpha\n\nRules of payment.\n")
        self.followed()

    def test_a_rename_with_an_edit_is_not_guessed(self):
        self.old.unlink()
        self.new.write_bytes(b"# Alpha\n\nRules of payment, revised.\n")
        self.dropped(["payment"])

    def test_two_files_with_that_content_are_not_guessed(self):
        os.rename(self.old, self.new)
        shutil.copyfile(self.new, self.root / "docs" / "copy.md")
        self.dropped(["copy", "payment"])

    def test_a_document_git_never_saw_is_not_guessed(self):
        self.doc("docs/draft.md", "# Draft\n")
        self.assertEqual(project.sync(self.root)["added"], ["draft"])
        os.rename(self.root / "docs" / "draft.md", self.root / "docs" / "final.md")
        report = project.sync(self.root)
        self.assertEqual((report["moved"], report["removed"], report["added"]), ([], ["draft"], ["final"]))

    def test_a_name_git_could_read_as_a_pattern(self):
        self.doc("docs/notes[1].md", "# Notes\n")
        self.commit("notes")
        self.assertEqual(project.sync(self.root)["added"], ["notes-1"])
        os.rename(self.root / "docs" / "notes[1].md", self.root / "docs" / "minutes.md")
        self.commit("rename")
        # As a pattern, "notes[1].md" also matches this file: git would answer with this later
        # commit, in which the document that was renamed is nowhere to be found.
        self.doc("docs/notes1.md", "# Other notes\n")
        self.commit("another file")
        report = project.sync(self.root)
        self.assertEqual(report["moved"], [{"id": "notes-1", "from": "docs/notes[1].md", "to": "docs/minutes.md"}])
        self.assertEqual((report["added"], report["removed"]), (["notes1"], []))

    def test_without_git_it_is_a_removal_and_an_addition(self):
        os.rename(self.old, self.new)
        real = shutil.which
        with mock.patch("dcr.project.shutil.which", side_effect=lambda name, *rest, **more: None if name == "git" else real(name, *rest, **more)):
            self.dropped(["payment"])

    def test_a_git_that_does_not_answer_is_not_waited_for_ever(self):
        os.rename(self.old, self.new)
        with mock.patch("dcr.project.subprocess.run", side_effect=subprocess.TimeoutExpired("git", 30)):
            self.dropped(["payment"])


class FromAnywhereInTheProject(ProjectCase):
    """The command and the server find the project without being told where it is."""

    def setUp(self):
        super().setUp()
        self.doc("docs/a.md", "# Alpha\n")
        self.deep = self.root / "src" / "deep"
        self.deep.mkdir(parents=True)

    def test_command_line_end_to_end(self):
        done = run_cli("init", cwd=self.root)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("dcr init | 1 documents indexed from docs", done.stdout.decode("utf-8"))
        self.assertEqual(run_cli("init", cwd=self.root).returncode, 1)
        self.assertIn("Alpha", run_cli("catalog", cwd=self.deep).stdout.decode("utf-8"))
        self.assertIn("# Alpha", run_cli("resolve", "a", cwd=self.deep).stdout.decode("utf-8"))
        self.assertEqual(run_cli("sync", "--check", cwd=self.deep).returncode, 0)
        self.doc("docs/b.md", "# Beta\n")
        self.assertEqual(run_cli("sync", "--check", cwd=self.deep).returncode, 1)
        self.assertIn("1 added", run_cli("sync", cwd=self.deep).stdout.decode("utf-8"))
        self.assertEqual(run_cli("validate", cwd=self.deep).returncode, 0)

    def test_init_does_not_climb_to_a_parent_project(self):
        run_cli("init", cwd=self.root)
        (self.deep / "note.md").write_text("# Note\n", encoding="utf-8")
        self.assertEqual(run_cli("init", cwd=self.deep).returncode, 0)
        self.assertTrue((self.deep / "dcr.json").exists())

    def test_root_resolution_order(self):
        run_cli("init", cwd=self.root)
        other = self.root.parent / "other"
        (other / "docs").mkdir(parents=True)
        (other / "docs" / "z.md").write_text("# Zeta\n", encoding="utf-8")
        run_cli("init", cwd=other)
        self.assertIn("Zeta", run_cli("catalog", root=other, cwd=self.deep).stdout.decode("utf-8"))
        self.assertIn("Zeta", run_cli("catalog", cwd=self.deep, env={"DCR_ROOT": str(other)}).stdout.decode("utf-8"))
        # Fourth review. The project Claude Code opened came before the one the command is run
        # in: from a nested project, `sync` updated the index of the outer one.
        self.assertIn("Alpha", run_cli("catalog", cwd=self.deep, env={"CLAUDE_PROJECT_DIR": str(other)}).stdout.decode("utf-8"))
        # A project folder announced by Claude Code but not indexed does not hide the one we are in.
        empty = self.root.parent / "empty"
        empty.mkdir()
        # It is the last place looked at: the one that answers when nothing is found from here.
        self.assertIn("Zeta", run_cli("catalog", cwd=empty, env={"CLAUDE_PROJECT_DIR": str(other)}).stdout.decode("utf-8"))
        self.assertIn("Alpha", run_cli("catalog", cwd=self.deep, env={"CLAUDE_PROJECT_DIR": str(empty)}).stdout.decode("utf-8"))
        self.assertEqual(find_root(str(other)), str(other))

    def rpc(self, cwd: Path, *messages: dict) -> list[dict]:
        payload = "".join(json.dumps(message) + "\n" for message in messages).encode("utf-8")
        done = subprocess.run([sys.executable, "-m", "dcr", "mcp"], cwd=cwd, env=clean_env(), input=payload, capture_output=True, timeout=30)
        return [json.loads(line) for line in done.stdout.decode("utf-8").splitlines()]

    INITIALIZE = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}}}
    LIST = {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
    CATALOG = {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "catalog", "arguments": {}}}

    def test_server_started_inside_an_indexed_project(self):
        run_cli("init", cwd=self.root)
        initialize, listing, catalog = self.rpc(self.deep, self.INITIALIZE, self.LIST, self.CATALOG)
        self.assertIn("catalog", initialize["result"]["instructions"])
        self.assertEqual([tool["name"] for tool in listing["result"]["tools"]], ["catalog", "resolve"])
        self.assertIn("Alpha", catalog["result"]["content"][0]["text"])

    def test_server_stays_silent_where_nothing_is_indexed(self):
        initialize, listing = self.rpc(self.deep, self.INITIALIZE, self.LIST)
        self.assertNotIn("instructions", initialize["result"])
        self.assertEqual(listing["result"]["tools"], [])

    def test_declared_server_command_really_starts(self):
        run_cli("init", cwd=self.root)
        server = json.loads((self.root / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["dcr"]
        payload = (json.dumps(self.LIST) + "\n").encode("utf-8")
        done = subprocess.run(
            [server["command"], *server["args"]], cwd=self.root, input=payload, capture_output=True, timeout=30,
            env={**clean_env(), **server.get("env", {})},
        )
        self.assertEqual(len(json.loads(done.stdout.decode("utf-8"))["result"]["tools"]), 2)


if __name__ == "__main__":
    unittest.main()
