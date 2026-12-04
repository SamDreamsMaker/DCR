"""Sequence notation: lexer and parser.

    sequence     = { sep }, ref, { sep, { sep }, ref }, { sep } ;
    ref          = file_ref | redirect_ref ;
    file_ref     = id ;
    redirect_ref = "@", id ;
    id           = id_start, { id_start | "-" | "_" } ;   (* 1 to 48 chars *)
    id_start     = "a".."z" | "0".."9" ;
    sep          = " " | "," ;

A separator is mandatory between two references: this is what makes two
adjacent references of the same kind expressible. Nothing is ever guessed or
auto-corrected; anything outside the grammar is an INVALID_SEQUENCE error.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import errors as E
from .errors import DcrError, Issue

MAX_ID_CHARS = 48
ID_PATTERN = r"[a-z0-9][a-z0-9_-]{0,%d}" % (MAX_ID_CHARS - 1)
_ID_RE = re.compile(ID_PATTERN)
_ID_CHARS = set("abcdefghijklmnopqrstuvwxyz0123456789-_")
_SEPARATORS = " ,"

HINT = (
    'Expected lowercase ids separated by spaces, redirects prefixed with "@", '
    'e.g. "backend-rules @data".'
)

FILE = "file"
REDIRECT = "redirect"


@dataclass(frozen=True)
class Ref:
    kind: str  # FILE | REDIRECT
    id: str

    def __str__(self) -> str:
        return f"@{self.id}" if self.kind == REDIRECT else self.id


def is_valid_id(value: object) -> bool:
    return isinstance(value, str) and _ID_RE.fullmatch(value) is not None


def _fail(message: str) -> DcrError:
    return DcrError([Issue(E.INVALID_SEQUENCE, f"{message} {HINT}")])


def parse(sequence: object, max_chars: int = 2000) -> tuple[Ref, ...]:
    """Turn a sequence string into references, or raise INVALID_SEQUENCE."""
    if not isinstance(sequence, str):
        raise _fail("The sequence must be a string.")
    if len(sequence) > max_chars:
        raise _fail(f"The sequence is {len(sequence)} characters long (limit {max_chars}).")

    refs: list[Ref] = []
    i, n = 0, len(sequence)
    while i < n:
        ch = sequence[i]
        if ch in _SEPARATORS:
            i += 1
            continue
        kind = FILE
        if ch == "@":
            kind = REDIRECT
            i += 1
        match = _ID_RE.match(sequence, i)
        if match is None:
            found = repr(sequence[i]) if i < n else "end of input"
            raise _fail(f"Invalid reference at position {i}: unexpected {found}.")
        end = match.end()
        if end < n and sequence[end] not in _SEPARATORS:
            if sequence[end] in _ID_CHARS:
                raise _fail(
                    f"Identifier starting at position {match.start()} is longer than "
                    f"{MAX_ID_CHARS} characters."
                )
            raise _fail(f"Invalid character {sequence[end]!r} at position {end}.")
        refs.append(Ref(kind, match.group()))
        i = end

    if not refs:
        raise _fail("The sequence is empty.")
    return tuple(refs)


def canonical(refs) -> str:
    """Single-space form of a parsed sequence."""
    return " ".join(str(ref) for ref in refs)
