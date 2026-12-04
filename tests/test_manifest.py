import json
import os
import unittest

from dcr import errors as E
from dcr.errors import DcrError
from dcr.manifest import Limits, load_manifest
from dcr.resolver import resolve
from dcr.validator import validate

from .support import RootCase


class ManifestStructure(RootCase):
    def load_codes(self) -> list[str]:
        with self.assertRaises(DcrError) as caught:
            load_manifest(self.root)
        self.messages = [issue.message for issue in caught.exception.issues]
        return caught.exception.codes

    def test_valid_manifest(self):
        self.build({"a": "A\n", "b": "B\n"}, {"both": "a b"})
        manifest = load_manifest(self.root)
        self.assertEqual(list(manifest.files), ["a", "b"])
        self.assertEqual(manifest.redirects["both"].sequence, "a b")
        self.assertEqual(manifest.limits, Limits())
        self.assertEqual(len(manifest.digest), 64)

    def test_missing_manifest(self):
        self.assertEqual(self.load_codes(), [E.IO_ERROR])

    def test_malformed_json(self):
        self.write_manifest('{"schema_version": 2, "files": {')
        self.assertEqual(self.load_codes(), [E.INVALID_MANIFEST])
        self.assertIn("line", self.messages[0])

    def test_not_utf8(self):
        self.write("dcr.json", b'{"schema_version": 2, "files": {"a": "\xff"}}')
        self.assertEqual(self.load_codes(), [E.INVALID_MANIFEST])

    def test_top_level_must_be_object(self):
        self.write_manifest("[]")
        self.assertEqual(self.load_codes(), [E.INVALID_MANIFEST])

    def test_wrong_schema_version(self):
        self.write_manifest({"schema_version": 1, "files": {"a": {"path": "a.md", "description": "d"}}})
        self.assertEqual(self.load_codes(), [E.INVALID_MANIFEST])

    def test_duplicate_id_is_detected(self):
        self.write_manifest(
            '{"schema_version": 2, "files": {'
            '"a": {"path": "a.md", "description": "one"}, "a": {"path": "b.md", "description": "two"}}}'
        )
        self.assertEqual(self.load_codes(), [E.INVALID_MANIFEST])
        self.assertIn("duplicate key", self.messages[0])

    def test_unknown_keys_are_rejected(self):
        self.write_manifest(
            {"schema_version": 2, "files": {"a": {"path": "a.md", "description": "d", "version": 1}}, "redirect": {}}
        )
        self.assertEqual(self.load_codes(), [E.INVALID_MANIFEST, E.INVALID_MANIFEST])

    def test_non_conforming_ids(self):
        for bad in ("A", "has space", "-x", "é", "a" * 49, ""):
            with self.subTest(id=bad):
                self.write_manifest({"schema_version": 2, "files": {bad: {"path": "a.md", "description": "d"}}})
                self.assertEqual(self.load_codes(), [E.INVALID_MANIFEST])
        self.write_manifest(
            {
                "schema_version": 2,
                "files": {"a": {"path": "a.md", "description": "d"}},
                "redirects": {"Bad": {"sequence": "a", "description": "d"}},
            }
        )
        self.assertEqual(self.load_codes(), [E.INVALID_MANIFEST])

    def test_description_is_mandatory_single_line_and_short(self):
        for description in (None, "", "   ", "two\nlines", "x" * 201):
            with self.subTest(description=description):
                entry = {"path": "a.md"}
                if description is not None:
                    entry["description"] = description
                self.write_manifest({"schema_version": 2, "files": {"a": entry}})
                self.assertEqual(self.load_codes(), [E.INVALID_MANIFEST])

    def test_ids_differing_only_by_path_case_collide(self):
        # v1 had files "A" and "a": on NTFS/APFS both map to the same file on disk.
        self.write_manifest(
            {
                "schema_version": 2,
                "files": {
                    "upper": {"path": "files/A.md", "description": "d"},
                    "lower": {"path": "files/a.md", "description": "d"},
                },
            }
        )
        self.assertEqual(self.load_codes(), [E.INVALID_MANIFEST])
        self.assertIn("same path", self.messages[0])

    def test_invalid_redirect_sequence(self):
        self.write_manifest(
            {
                "schema_version": 2,
                "files": {"a": {"path": "a.md", "description": "d"}},
                "redirects": {"r": {"sequence": "a/b", "description": "d"}, "empty": {"sequence": "", "description": "d"}},
            }
        )
        self.assertEqual(self.load_codes(), [E.INVALID_RESOURCE, E.INVALID_RESOURCE])

    def test_limits_override_and_validation(self):
        self.build({"a": "A\n"}, limits={"max_files": 3})
        self.assertEqual(load_manifest(self.root).limits.max_files, 3)
        for bad in ({"max_files": 0}, {"max_files": "3"}, {"max_files": True}, {"unknown": 1}, {"max_depth": 201}):
            with self.subTest(limits=bad):
                self.build({"a": "A\n"}, limits=bad)
                self.assertEqual(self.load_codes(), [E.INVALID_MANIFEST])

    def test_all_issues_are_reported_together(self):
        self.write_manifest(
            {
                "schema_version": 2,
                "files": {"Bad": {"path": "a.md", "description": "d"}, "b": {"path": "../b.md", "description": "d"}},
                "redirects": {"r": {"sequence": "?", "description": "d"}},
            }
        )
        self.assertEqual(self.load_codes(), [E.INVALID_MANIFEST, E.PATH_OUTSIDE_ROOT, E.INVALID_RESOURCE])


class PathConfinement(RootCase):
    def test_lexical_escapes_are_rejected(self):
        outside = self.root.parent / "secret.md"
        outside.write_text("secret", encoding="utf-8")
        candidates = [
            "../secret.md",
            "files/../../secret.md",
            "/etc/passwd",
            "C:/Windows/win.ini",
            "C:secret.md",
            "\\\\server\\share\\x.md",
            "files\\..\\..\\secret.md",
            "./a.md",
            "files//a.md",
            str(outside),
        ]
        for path in candidates:
            with self.subTest(path=path):
                self.write_manifest({"schema_version": 2, "files": {"a": {"path": path, "description": "d"}}})
                with self.assertRaises(DcrError) as caught:
                    load_manifest(self.root)
                self.assertEqual(caught.exception.codes, [E.PATH_OUTSIDE_ROOT])

    def test_link_escaping_the_root_is_rejected(self):
        # A path that is lexically inside the root but leaves it through a link.
        outside = self.root.parent / "outside"
        outside.mkdir()
        (outside / "secret.md").write_text("secret", encoding="utf-8")
        link = self.root / "linked"
        try:
            os.symlink(outside, link, target_is_directory=True)
        except (OSError, NotImplementedError):
            try:  # Windows without the symlink privilege: a junction needs none.
                import _winapi

                _winapi.CreateJunction(str(outside), str(link))
            except (ImportError, OSError):
                self.skipTest("neither symlinks nor junctions are available on this machine")
        self.assertEqual((link / "secret.md").read_text(encoding="utf-8"), "secret")  # the link works
        self.write_manifest({"schema_version": 2, "files": {"a": {"path": "linked/secret.md", "description": "d"}}})
        with self.assertRaises(DcrError) as caught:
            resolve(load_manifest(self.root), "a")
        self.assertEqual(caught.exception.codes, [E.PATH_OUTSIDE_ROOT])
        self.assertNotIn("secret", str(caught.exception))
        _, issues = validate(self.root)
        self.assertEqual([issue.code for issue in issues], [E.PATH_OUTSIDE_ROOT])

    def test_errors_do_not_leak_absolute_paths(self):
        self.build({"a": "A\n"})
        (self.root / "files" / "a.md").unlink()
        with self.assertRaises(DcrError) as caught:
            resolve(load_manifest(self.root), "a")
        self.assertEqual(caught.exception.codes, [E.IO_ERROR])
        self.assertNotIn(str(self.root), str(caught.exception))
        self.assertNotIn(str(self.root), json.dumps([issue.to_dict() for issue in caught.exception.issues]))


class WholeBaseValidation(RootCase):
    def codes(self) -> list[str]:
        _, issues = validate(self.root)
        self.issues = issues
        return [issue.code for issue in issues]

    def test_clean_base(self):
        self.build({"a": "A\n", "b": "B\n"}, {"r": "a b", "s": "@r a"})
        self.assertEqual(self.codes(), [])

    def test_structural_errors_are_returned_not_raised(self):
        self.write_manifest("{")
        manifest, issues = validate(self.root)
        self.assertIsNone(manifest)
        self.assertEqual([issue.code for issue in issues], [E.INVALID_MANIFEST])

    def test_missing_and_oversized_and_binary_files(self):
        self.build({"gone": "x\n", "big": "x" * 50, "binary": "x\n"}, limits={"max_file_bytes": 40})
        (self.root / "files" / "gone.md").unlink()
        (self.root / "files" / "binary.md").write_bytes(b"\xff\xfe\x00")
        self.assertEqual(self.codes(), [E.IO_ERROR, E.MAX_FILE_SIZE_EXCEEDED, E.INVALID_RESOURCE])

    def test_empty_file_is_a_warning(self):
        self.build({"a": ""})
        self.assertEqual(self.codes(), [E.INVALID_RESOURCE])
        self.assertEqual(self.issues[0].severity, "warning")

    def test_dangling_references_reported_once_each(self):
        self.build({"a": "A\n"}, {"r": "a ghost @nowhere", "s": "@r"})
        self.assertEqual(self.codes(), [E.UNKNOWN_FILE, E.UNKNOWN_REDIRECT])
        self.assertTrue(all(issue.resource_id == "@r" for issue in self.issues))

    def test_cycles_reported_once_per_cycle(self):
        self.build({"a": "A\n"}, {"1": "@2", "2": "@3", "3": "@1", "self": "a @self", "ok": "a"})
        self.assertEqual(self.codes(), [E.CIRCULAR_REDIRECT, E.CIRCULAR_REDIRECT])
        self.assertEqual(sorted(self.issues[0].details["cycle"][:-1]), ["1", "2", "3"])
        self.assertEqual(self.issues[1].details["cycle"], ["self", "self"])

    def test_redirect_too_deep_or_too_big(self):
        chain = {str(i): f"@{i + 1}" for i in range(1, 5)}
        chain["5"] = "a"
        self.build({"a": "A\n"}, chain, limits={"max_depth": 3})
        self.assertIn(E.MAX_DEPTH_EXCEEDED, self.codes())
        # Each file fits alone (31 bytes + 38 of delimiters), the two together do not.
        self.build({"a": "x" * 30, "b": "y" * 30}, {"all": "a b"}, limits={"max_context_bytes": 120})
        self.assertEqual(self.codes(), [E.MAX_CONTEXT_SIZE_EXCEEDED])
        self.assertEqual(self.issues[0].resource_id, "@all")
        self.assertIn("138 bytes", self.issues[0].message)


if __name__ == "__main__":
    unittest.main()
