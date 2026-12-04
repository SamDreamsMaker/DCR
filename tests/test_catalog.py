import unittest

from dcr import api
from dcr import errors as E
from dcr.errors import DcrError
from dcr.manifest import groups_of, load_manifest

from .support import RootCase


class CatalogCase(RootCase):
    def layout(self, paths: dict[str, str], redirects: dict[str, str] | None = None, flat_limit: int | None = None,
               groups: object = None, sources: list[str] | None = ("docs",), limits: dict | None = None) -> None:
        document = {"schema_version": 2, "files": {}, "redirects": {}}
        if sources is not None:
            document["sources"] = list(sources)
        if flat_limit is not None:
            document["limits"] = {"max_flat_catalog_bytes": flat_limit}
        if limits is not None:
            document.setdefault("limits", {}).update(limits)
        if groups is not None:
            document["groups"] = groups
        for file_id, path in paths.items():
            self.write(path, f"content of {file_id}\n")
            document["files"][file_id] = {"path": path, "description": f"About {file_id}"}
        for redirect_id, sequence in (redirects or {}).items():
            document["redirects"][redirect_id] = {"sequence": sequence, "description": f"Set {redirect_id}"}
        self.write_manifest(document)

    def groups(self) -> dict[str, list[str]]:
        return {name: [entry.id for entry in entries] for name, entries in groups_of(load_manifest(self.root)).items()}


class Grouping(CatalogCase):
    """A group is the folder of a document, named from the single source folder or else from the root."""

    def test_group_is_the_folder_below_the_source(self):
        self.layout({"a": "docs/api/a.md", "b": "docs/api/b.md", "c": "docs/ops/c.md", "d": "docs/ops/runbooks/d.md"})
        self.assertEqual(self.groups(), {"api": ["a", "b"], "ops": ["c"], "ops/runbooks": ["d"]})

    def test_files_directly_in_the_source(self):
        self.layout({"top": "docs/readme.md", "a": "docs/api/a.md"})
        self.assertEqual(self.groups(), {".": ["top"], "api": ["a"]})

    def test_without_source_names_start_at_the_root(self):
        self.layout({"a": "one/a.md", "b": "two/b.md", "c": "c.md", "d": "one/deep/d.md"}, sources=None)
        self.assertEqual(self.groups(), {".": ["c"], "one": ["a"], "one/deep": ["d"], "two": ["b"]})

    def test_several_sources_or_the_root_as_source_name_from_the_root(self):
        paths = {"a": "docs/api/a.md", "b": "guide/b.md"}
        for sources in (["docs", "guide"], ["."]):
            with self.subTest(sources=sources):
                self.layout(paths, sources=sources)
                self.assertEqual(self.groups(), {"docs/api": ["a"], "guide": ["b"]})

    def test_a_nested_source_is_removed_whole(self):
        self.layout({"a": "site/docs/api/a.md", "b": "site/docs/b.md"}, sources=["site/docs"])
        self.assertEqual(self.groups(), {".": ["b"], "api": ["a"]})

    def test_a_document_outside_the_source_keeps_its_full_folder(self):
        self.layout({"a": "docs/api/a.md", "top": "README.md", "other": "docs-old/x.md"})
        self.assertEqual(self.groups(), {".": ["top"], "api": ["a"], "docs-old": ["other"]})

    def test_adding_a_document_never_renames_a_group(self):
        # The name of a group used to depend on the folder shared by all documents: one new
        # file at the root renamed every group, and their descriptions no longer matched.
        paths = {"a": "guide/api/a.md", "b": "guide/ops/b.md"}
        for sources in (None, ["."], ["guide"]):
            with self.subTest(sources=sources):
                self.layout(paths, sources=sources)
                before = self.groups()
                self.layout({**paths, "top": "README.md"}, sources=sources)
                after = self.groups()
                self.assertEqual({name: ids for name, ids in after.items() if name != "."}, before)

    def test_single_folder_gives_a_single_group(self):
        self.layout({"a": "files/a.md", "b": "files/b.md"}, sources=["files"])
        self.assertEqual(self.groups(), {".": ["a", "b"]})

    def test_group_name_is_always_one_plain_word(self):
        self.layout({"a": "docs/my notes, old/a.md", "b": "docs/other/b.md"})
        self.assertEqual(list(self.groups()), ["my-notes-old", "other"])
        self.assertTrue(api.catalog(self.root, "my-notes-old").ok)

    def test_groups_are_sorted_and_files_keep_manifest_order(self):
        self.layout({"z": "docs/b/z.md", "y": "docs/a/y.md", "x": "docs/b/x.md"})
        self.assertEqual(self.groups(), {"a": ["y"], "b": ["z", "x"]})
        self.assertEqual(list(self.groups()), ["a", "b"])


PATHS = {"a": "docs/api/a.md", "b": "docs/api/b.md", "c": "docs/ops/c.md", "d": "docs/ops/runbooks/d.md"}


class DefaultLevel(CatalogCase):
    """Without argument: the whole catalog while it is small, the overview above the limit."""

    def test_small_base_gets_everything_in_one_call(self):
        self.layout(PATHS, {"both": "a c"})
        outcome = api.catalog(self.root)
        self.assertEqual(outcome.text, api.catalog(self.root, "*").text)
        self.assertIn("About a", outcome.text)

    def test_base_over_the_limit_gets_the_overview(self):
        self.layout(PATHS, {"both": "a c"})
        size = len(api.catalog(self.root, "*").text.encode("utf-8"))
        self.layout(PATHS, {"both": "a c"}, flat_limit=size)  # exactly at the limit: still everything
        self.assertIn("About a", api.catalog(self.root).text)
        self.layout(PATHS, {"both": "a c"}, flat_limit=size - 1)
        outcome = api.catalog(self.root)
        self.assertIn("4 files in 3 groups", outcome.text)
        self.assertNotIn("About a", outcome.text)
        self.assertIn("About a", api.catalog(self.root, "*").text)  # "*" ignores this threshold

    def test_overview_can_be_forced_on_a_small_base(self):
        self.layout(PATHS)
        self.assertIn("4 files in 3 groups", api.catalog(self.root, overview=True).text)
        self.assertIn("About a", api.catalog(self.root, "api", overview=True).text)  # group names win


class GroupDescriptions(CatalogCase):
    """Optional one-line description of a group, declared in the manifest."""

    def test_shown_in_the_overview_and_in_the_detail(self):
        self.layout(PATHS, flat_limit=1, groups={"api": "Rules of the public API", "ops/runbooks": "One runbook per service"})
        overview = api.catalog(self.root)
        self.assertIn("  api (2) - Rules of the public API: a b\n", overview.text)
        self.assertIn("  ops (1): c\n", overview.text)  # a group without description is unchanged
        self.assertIn("  ops/runbooks (1) - One runbook per service: d\n", overview.text)
        self.assertEqual(overview.data["groups"][0], {"name": "api", "description": "Rules of the public API", "files": ["a", "b"]})
        self.assertNotIn("description", overview.data["groups"][1])
        detail = api.catalog(self.root, "api ops")
        self.assertIn("api - Rules of the public API:\n", detail.text)
        self.assertIn("\nops:\n", detail.text)
        self.assertEqual(detail.data["groups"][0]["description"], "Rules of the public API")

    def test_full_catalog_is_not_affected(self):
        self.layout(PATHS)
        plain = api.catalog(self.root, "*").text
        self.layout(PATHS, groups={"api": "Rules of the public API"})
        self.assertEqual(api.catalog(self.root, "*").text, plain)

    def test_a_description_without_folder_is_a_warning_not_a_broken_base(self):
        self.layout(PATHS, flat_limit=1, groups={"apis": "Typo", "ops": "Fine"})
        outcome = api.catalog(self.root)
        self.assertTrue(outcome.ok)  # the base stays usable when documents move
        self.assertIn("  ops (1) - Fine: c\n", outcome.text)
        self.assertNotIn("Typo", outcome.text)
        checked = api.validate_base(self.root)
        self.assertTrue(checked.ok)
        self.assertEqual([(item["code"], item["resource_id"]) for item in checked.data["warnings"]], [(E.INVALID_MANIFEST, "apis")])
        self.assertIn("api, ops, ops/runbooks", checked.data["warnings"][0]["message"])

    def test_description_rules_are_those_of_documents(self):
        for bad in ("", "   ", "two\nlines", "x" * 201, 12, None):
            with self.subTest(description=bad):
                self.layout(PATHS, groups={"api": bad})
                with self.assertRaises(DcrError) as caught:
                    load_manifest(self.root)
                self.assertEqual(caught.exception.codes, [E.INVALID_MANIFEST])

    def test_groups_must_be_an_object(self):
        self.layout(PATHS, groups=["api"])
        with self.assertRaises(DcrError) as caught:
            load_manifest(self.root)
        self.assertEqual(caught.exception.codes, [E.INVALID_MANIFEST])

    def test_absent_or_empty_is_fine(self):
        self.layout(PATHS, groups={})
        self.assertEqual(load_manifest(self.root).group_descriptions, {})
        self.layout(PATHS)
        self.assertEqual(load_manifest(self.root).group_descriptions, {})


class Levels(CatalogCase):
    def setUp(self):
        super().setUp()
        self.layout(PATHS, {"both": "a c", "loop": "@loop"}, flat_limit=1)

    def test_overview_lists_every_id_and_no_description(self):
        outcome = api.catalog(self.root)
        self.assertTrue(outcome.ok)
        self.assertEqual(
            outcome.text,
            "dcr catalog | 4 files in 3 groups | 2 redirects\n"
            "redirects:\n"
            f"  @both ~{outcome.data['redirects'][0]['est_tokens']} = a c - Set both\n"
            "  @loop INVALID (CIRCULAR_REDIRECT) = @loop - Set loop\n"
            'groups (ids only; descriptions: catalog "<group> <group>"):\n'
            "  api (2): a b\n"
            "  ops (1): c\n"
            "  ops/runbooks (1): d\n",
        )
        self.assertEqual(outcome.data["groups"], [
            {"name": "api", "files": ["a", "b"]},
            {"name": "ops", "files": ["c"]},
            {"name": "ops/runbooks", "files": ["d"]},
        ])
        self.assertEqual(outcome.data["files_total"], 4)

    def test_blank_argument_is_the_overview(self):
        for blank in (None, "", "   ", " , "):
            self.assertEqual(api.catalog(self.root, blank).text, api.catalog(self.root).text)

    def test_detail_of_selected_groups_only(self):
        outcome = api.catalog(self.root, "ops/runbooks api")
        self.assertEqual(outcome.text.splitlines()[0], "dcr catalog | 2 groups | 3 files")
        self.assertEqual([group["name"] for group in outcome.data["groups"]], ["ops/runbooks", "api"])  # as requested
        self.assertEqual([item["id"] for item in outcome.data["groups"][1]["files"]], ["a", "b"])
        self.assertEqual(outcome.data["groups"][0]["files"][0]["description"], "About d")
        self.assertIn("About a", outcome.text)
        self.assertNotIn("About c", outcome.text)
        self.assertNotIn("@both", outcome.text)

    def test_a_group_does_not_include_its_subdirectories(self):
        outcome = api.catalog(self.root, "ops")
        self.assertEqual([item["id"] for item in outcome.data["groups"][0]["files"]], ["c"])

    def test_separators_and_repeats(self):
        self.assertEqual(api.catalog(self.root, "api,ops  api").text, api.catalog(self.root, "api ops").text)

    def test_unknown_groups_are_all_reported_with_suggestions(self):
        outcome = api.catalog(self.root, "api opss nothing")
        self.assertFalse(outcome.ok)
        errors = outcome.data["errors"]
        self.assertEqual([error["code"] for error in errors], [E.UNKNOWN_GROUP, E.UNKNOWN_GROUP])
        self.assertEqual(errors[0]["resource_id"], "opss")
        self.assertEqual(errors[0]["suggestions"][0], "ops")
        self.assertNotIn("suggestions", errors[1])
        self.assertNotIn("About a", outcome.text)  # all or nothing here too

    def test_star_gives_the_flat_list_of_everything(self):
        outcome = api.catalog(self.root, "*")
        self.assertEqual(outcome.text.splitlines()[0], "dcr catalog | 4 files | 2 redirects")
        self.assertEqual([item["id"] for item in outcome.data["files"]], ["a", "b", "c", "d"])
        for file_id in "abcd":
            self.assertIn(f"About {file_id}", outcome.text)
        self.assertEqual(api.catalog(self.root, "api *").text, outcome.text)

    def test_every_level_is_deterministic(self):
        for groups in (None, "api", "*"):
            self.assertEqual(api.catalog(self.root, groups).text, api.catalog(self.root, groups).text)

    def test_missing_file_is_flagged_not_fatal(self):
        (self.root / "docs" / "ops" / "c.md").unlink()
        self.assertIn("  c UNREADABLE - About c", api.catalog(self.root, "ops").text)
        self.assertTrue(api.catalog(self.root).ok)


class SizeLimit(CatalogCase):
    """No answer of `catalog` is larger than max_context_bytes: it says what to ask instead."""

    def big(self, limit: int) -> None:
        paths = {f"{group}{number}": f"docs/{group}/{number}.md" for group in ("alpha", "beta") for number in range(12)}
        self.layout(paths, {"both": "alpha0 beta0"}, limits={"max_context_bytes": limit})

    def size(self, *args, **kwargs) -> int:
        self.big(1_000_000)
        return len(api.catalog(self.root, *args, **kwargs).text.encode("utf-8"))

    def refused(self, outcome) -> dict:
        self.assertFalse(outcome.ok)
        self.assertEqual([error["code"] for error in outcome.data["errors"]], [E.MAX_CONTEXT_SIZE_EXCEEDED])
        return outcome.data["errors"][0]

    def test_full_catalog_at_and_over_the_limit(self):
        size = self.size("*")
        self.big(size)
        self.assertTrue(api.catalog(self.root, "*").ok)
        self.big(size - 1)
        error = self.refused(api.catalog(self.root, "*"))
        self.assertEqual(error["details"]["bytes"], size)
        self.assertIn("overview", error["message"])

    def test_default_answer_falls_back_to_the_overview(self):
        size = self.size("*")
        self.big(size - 1)  # the flat-catalog threshold alone would allow the full catalog
        outcome = api.catalog(self.root)
        self.assertTrue(outcome.ok)
        self.assertIn("24 files in 2 groups", outcome.text)
        self.assertLessEqual(len(outcome.text.encode("utf-8")), size - 1)

    def test_overview_drops_the_ids_before_giving_up(self):
        with_ids = self.size(overview=True)
        self.big(with_ids - 1)
        outcome = api.catalog(self.root, overview=True)
        self.assertTrue(outcome.ok)
        self.assertIn("names only", outcome.text)
        self.assertIn("  alpha (12)\n", outcome.text)
        self.assertNotIn("alpha0 alpha1", outcome.text)
        self.assertEqual(outcome.data["groups"][0], {"name": "alpha", "files_total": 12})
        self.assertIn("@both", outcome.text)
        names_only = len(outcome.text.encode("utf-8"))
        self.big(names_only - 1)
        self.assertIn("overview", self.refused(api.catalog(self.root, overview=True))["message"])

    def test_groups_over_the_limit_are_refused_with_their_sizes(self):
        both, alone = self.size("alpha beta"), self.size("alpha")
        self.big(both - 1)
        error = self.refused(api.catalog(self.root, "alpha beta"))
        self.assertIn("fewer groups", error["message"])
        self.assertEqual(set(error["details"]["groups"]), {"alpha", "beta"})
        self.assertTrue(api.catalog(self.root, "alpha").ok)  # one at a time fits
        self.big(alone - 1)
        self.assertIn("cannot be listed in one answer", self.refused(api.catalog(self.root, "alpha"))["message"])


if __name__ == "__main__":
    unittest.main()
