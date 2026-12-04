import unittest

from dcr import errors as E
from dcr.errors import DcrError
from dcr.notation import FILE, REDIRECT, Ref, canonical, is_valid_id, parse


def kinds(sequence: str) -> list[tuple[str, str]]:
    return [(ref.kind, ref.id) for ref in parse(sequence)]


class ParseValid(unittest.TestCase):
    def test_single_file(self):
        self.assertEqual(kinds("backend-rules"), [(FILE, "backend-rules")])

    def test_single_redirect(self):
        self.assertEqual(kinds("@data"), [(REDIRECT, "data")])

    def test_mixed_sequence_keeps_order(self):
        self.assertEqual(
            kinds("a @124 b @8 c"),
            [(FILE, "a"), (REDIRECT, "124"), (FILE, "b"), (REDIRECT, "8"), (FILE, "c")],
        )

    def test_two_adjacent_files_are_two_references(self):
        # The case the v1 separator-less notation could not express: "AB" was one file.
        self.assertEqual(kinds("a b"), [(FILE, "a"), (FILE, "b")])
        self.assertEqual(kinds("ab"), [(FILE, "ab")])

    def test_two_adjacent_redirects(self):
        self.assertEqual(kinds("@8 @98"), [(REDIRECT, "8"), (REDIRECT, "98")])

    def test_ids_are_strings_not_numbers(self):
        self.assertEqual(kinds("@008 @8"), [(REDIRECT, "008"), (REDIRECT, "8")])

    def test_digits_and_separators_inside_ids(self):
        self.assertEqual(kinds("oauth2 adr-007_v2"), [(FILE, "oauth2"), (FILE, "adr-007_v2")])

    def test_commas_and_repeated_separators(self):
        self.assertEqual(kinds("  a,b ,  @c,, d  "), [(FILE, "a"), (FILE, "b"), (REDIRECT, "c"), (FILE, "d")])

    def test_canonical_form(self):
        self.assertEqual(canonical(parse(" a,@b   c ")), "a @b c")

    def test_longest_identifier(self):
        ident = "a" * 48
        self.assertEqual(kinds(ident), [(FILE, ident)])

    def test_very_long_sequence_within_limit(self):
        sequence = " ".join(f"f{i}" for i in range(300))
        self.assertEqual(len(parse(sequence)), 300)

    def test_ref_string_form(self):
        self.assertEqual(str(Ref(REDIRECT, "data")), "@data")
        self.assertEqual(str(Ref(FILE, "data")), "data")


class ParseInvalid(unittest.TestCase):
    def assert_invalid(self, sequence, fragment: str = ""):
        with self.assertRaises(DcrError) as caught:
            parse(sequence)
        self.assertEqual(caught.exception.codes, [E.INVALID_SEQUENCE])
        self.assertIn(fragment, caught.exception.issues[0].message)

    def test_empty(self):
        self.assert_invalid("", "empty")

    def test_only_separators(self):
        self.assert_invalid(" , ,", "empty")

    def test_not_a_string(self):
        self.assert_invalid(None, "must be a string")
        self.assert_invalid(["a"], "must be a string")

    def test_uppercase_is_rejected_not_folded(self):
        self.assert_invalid("Backend-Rules", "position 0")

    def test_special_characters(self):
        for sequence in ("a/b", "a..b", "a;b", "a\tb", "a\nb", "../x", "a#b", "é"):
            with self.subTest(sequence=sequence):
                self.assert_invalid(sequence)

    def test_missing_separator_between_references(self):
        self.assert_invalid("a@b", "position 1")

    def test_dangling_or_doubled_sigil(self):
        self.assert_invalid("@", "end of input")
        self.assert_invalid("a @", "end of input")
        self.assert_invalid("@@a")
        self.assert_invalid("@ a")

    def test_id_cannot_start_with_separator_character(self):
        self.assert_invalid("-a")
        self.assert_invalid("_a")

    def test_identifier_too_long(self):
        self.assert_invalid("a" * 49, "longer than 48")

    def test_sequence_too_long(self):
        self.assert_invalid("a " * 1001, "limit 2000")

    def test_error_carries_a_usage_hint(self):
        with self.assertRaises(DcrError) as caught:
            parse("A-12")
        self.assertIn("@", caught.exception.issues[0].message)


class IdValidation(unittest.TestCase):
    def test_valid(self):
        for value in ("a", "8", "008", "arch-overview", "x_1"):
            self.assertTrue(is_valid_id(value), value)

    def test_invalid(self):
        for value in ("", "A", "-a", "a b", "@a", "a.b", "a" * 49, None, 8):
            self.assertFalse(is_valid_id(value), value)


if __name__ == "__main__":
    unittest.main()
