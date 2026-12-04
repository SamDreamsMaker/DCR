"""Structured errors shared by every DCR layer."""

from __future__ import annotations

from dataclasses import dataclass

INVALID_SEQUENCE = "INVALID_SEQUENCE"
UNKNOWN_FILE = "UNKNOWN_FILE"
UNKNOWN_REDIRECT = "UNKNOWN_REDIRECT"
UNKNOWN_GROUP = "UNKNOWN_GROUP"
CIRCULAR_REDIRECT = "CIRCULAR_REDIRECT"
MAX_DEPTH_EXCEEDED = "MAX_DEPTH_EXCEEDED"
MAX_EXPANSIONS_EXCEEDED = "MAX_EXPANSIONS_EXCEEDED"
MAX_FILES_EXCEEDED = "MAX_FILES_EXCEEDED"
MAX_FILE_SIZE_EXCEEDED = "MAX_FILE_SIZE_EXCEEDED"
MAX_CONTEXT_SIZE_EXCEEDED = "MAX_CONTEXT_SIZE_EXCEEDED"
INVALID_MANIFEST = "INVALID_MANIFEST"
INVALID_RESOURCE = "INVALID_RESOURCE"
PATH_OUTSIDE_ROOT = "PATH_OUTSIDE_ROOT"
IO_ERROR = "IO_ERROR"
INDEX_OUT_OF_DATE = "INDEX_OUT_OF_DATE"  # `sync --check` only: the index is sound, the documents changed


@dataclass(frozen=True)
class Issue:
    """One problem, in the stable shape returned to callers."""

    code: str
    message: str
    resource_id: str | None = None
    suggestions: tuple[str, ...] = ()
    details: dict | None = None
    severity: str = "error"  # "error" | "warning" (warnings only come from validate)

    def to_dict(self) -> dict:
        out: dict = {"code": self.code, "message": self.message}
        if self.resource_id is not None:
            out["resource_id"] = self.resource_id
        if self.suggestions:
            out["suggestions"] = list(self.suggestions)
        if self.details:
            out["details"] = self.details
        if self.severity != "error":
            out["severity"] = self.severity
        return out

    def to_text(self) -> str:
        text = f"{self.code}: {self.message}"
        if self.suggestions:
            text += f" (did you mean: {', '.join(self.suggestions)}?)"
        return text


class DcrError(Exception):
    """A failed operation. Carries every issue found, not only the first."""

    def __init__(self, issues):
        self.issues: tuple[Issue, ...] = tuple(issues)
        super().__init__("; ".join(issue.to_text() for issue in self.issues))

    @property
    def codes(self) -> list[str]:
        return [issue.code for issue in self.issues]
