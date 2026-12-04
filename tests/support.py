"""Helpers to build throw-away DCR roots."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
DEMO_ROOT = PROJECT / "examples" / "nebula"


class RootCase(unittest.TestCase):
    """Test case owning a temporary DCR root."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "base"
        self.root.mkdir()

    def write(self, relative: str, content: str | bytes) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, str):
            content = content.encode("utf-8")
        path.write_bytes(content)
        return path

    def write_manifest(self, document: object) -> None:
        text = document if isinstance(document, str) else json.dumps(document, ensure_ascii=False)
        self.write("dcr.json", text)

    def build(self, files: dict[str, str], redirects: dict[str, str] | None = None, limits: dict | None = None) -> None:
        """Create files/<id>.md for each file plus the manifest."""
        document: dict = {"schema_version": 2, "sources": ["files"], "files": {}, "redirects": {}}
        for file_id, content in files.items():
            self.write(f"files/{file_id}.md", content)
            document["files"][file_id] = {"path": f"files/{file_id}.md", "description": f"About {file_id}"}
        for redirect_id, sequence in (redirects or {}).items():
            document["redirects"][redirect_id] = {"sequence": sequence, "description": f"Set {redirect_id}"}
        if limits:
            document["limits"] = limits
        self.write_manifest(document)


def clean_env(extra: dict | None = None) -> dict:
    """Environment of a child process: the source tree importable from any folder, and
    nothing inherited that would point the command at another project."""
    env = {key: value for key, value in os.environ.items() if key not in ("DCR_ROOT", "DCR_LOG", "CLAUDE_PROJECT_DIR")}
    env["PYTHONPATH"] = str(PROJECT)
    env.update(extra or {})
    return env


def run_cli(*args: str, root: Path | None = None, env: dict | None = None, cwd: Path | None = None) -> subprocess.CompletedProcess:
    command = [sys.executable, "-m", "dcr"]
    if root is not None:
        command += ["--root", str(root)]
    return subprocess.run(command + list(args), cwd=cwd or PROJECT, env=clean_env(env), capture_output=True)
