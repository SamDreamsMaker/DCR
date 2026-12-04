"""CLI and MCP adapter, exercised as real subprocesses."""

import json
import subprocess
import sys
import unittest

from dcr import api
from dcr.mcp_server import TOOLS

from .support import DEMO_ROOT, PROJECT, RootCase, run_cli


class Cli(RootCase):
    def setUp(self):
        super().setUp()
        self.build({"a": "Alpha é\n", "b": "Beta\n"}, {"both": "a b"})

    def test_resolve_text_output_is_utf8_with_lf(self):
        done = run_cli("resolve", "@both", root=self.root)
        self.assertEqual(done.returncode, 0)
        self.assertNotIn(b"\r", done.stdout)
        text = done.stdout.decode("utf-8")
        header, _, context = text.partition("\n")
        self.assertRegex(header, r"^dcr ok \| 2 files \| ~\d+ tok \| \d+ bytes \| hash [0-9a-f]{12}$")
        self.assertIn("Alpha é\n", context)

    def test_resolve_json_contract(self):
        done = run_cli("resolve", "a @both", "--exclude", "b", "--json", root=self.root)
        data = json.loads(done.stdout.decode("utf-8"))
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["input_sequence"], "a @both")
        self.assertEqual([item["id"] for item in data["resolved_files"]], ["a"])
        self.assertEqual(data["omitted_files"], ["b"])
        self.assertEqual(data["resolved_redirects"], ["both"])
        self.assertTrue(data["content_hash"].startswith("sha256:"))
        self.assertEqual(data["statistics"]["files_loaded"], 1)
        self.assertEqual(data["statistics"]["duplicates_removed"], 1)
        self.assertEqual(data["statistics"]["bytes_returned"], len(data["context"].encode("utf-8")))
        self.assertEqual(set(data["resolved_files"][0]), {"id", "bytes", "sha256", "est_tokens"})

    def test_text_and_json_carry_the_same_context(self):
        text = run_cli("resolve", "@both", root=self.root).stdout.decode("utf-8")
        data = json.loads(run_cli("resolve", "@both", "--json", root=self.root).stdout.decode("utf-8"))
        self.assertEqual(text.partition("\n")[2], data["context"])

    def test_error_exit_code_and_stable_format(self):
        done = run_cli("resolve", "a ghost", "--json", root=self.root)
        self.assertEqual(done.returncode, 1)
        data = json.loads(done.stdout.decode("utf-8"))
        self.assertEqual(data, {"status": "error", "errors": [
            {"code": "UNKNOWN_FILE", "message": "unknown file 'ghost'", "resource_id": "ghost"}]})
        text = run_cli("resolve", "a ghost", root=self.root).stdout.decode("utf-8")
        self.assertEqual(text, "dcr error | UNKNOWN_FILE: unknown file 'ghost'\n")

    def test_full_catalog(self):
        text = run_cli("catalog", "--all", root=self.root).stdout.decode("utf-8")
        self.assertIn("dcr catalog | 2 files | 1 redirects", text)
        self.assertRegex(text, r"  a ~\d+ - About a\n")
        self.assertRegex(text, r"  @both ~\d+ = a b - Set both\n")
        self.assertEqual(text, run_cli("catalog", "*", root=self.root).stdout.decode("utf-8"))

    def test_catalog_levels(self):
        self.assertEqual(run_cli("catalog", root=self.root).stdout, run_cli("catalog", "--all", root=self.root).stdout)
        overview = run_cli("catalog", "--overview", root=self.root).stdout.decode("utf-8")
        self.assertIn("dcr catalog | 2 files in 1 groups | 1 redirects", overview)
        self.assertRegex(overview, r"  @both ~\d+ = a b - Set both\n")
        self.assertIn("  . (2): a b\n", overview)
        self.assertNotIn("About a", overview)  # no per-document description at this level
        detail = run_cli("catalog", ".", root=self.root).stdout.decode("utf-8")
        self.assertIn("dcr catalog | 1 groups | 2 files", detail)
        self.assertRegex(detail, r"  a ~\d+ - About a\n")
        done = run_cli("catalog", "nowhere", root=self.root)
        self.assertEqual(done.returncode, 1)
        self.assertIn("UNKNOWN_GROUP", done.stdout.decode("utf-8"))

    def test_catalog_survives_a_broken_redirect(self):
        self.build({"a": "x\n"}, {"loop": "@loop", "fine": "a"})
        done = run_cli("catalog", root=self.root)
        text = done.stdout.decode("utf-8")
        self.assertEqual(done.returncode, 0)
        self.assertIn("@loop INVALID (CIRCULAR_REDIRECT)", text)
        self.assertRegex(text, r"@fine ~\d+ = a")

    def test_plan_has_no_content(self):
        text = run_cli("plan", "@both", root=self.root).stdout.decode("utf-8")
        self.assertIn("dcr plan | 2 files", text)
        self.assertNotIn("Alpha", text)

    def test_validate_exit_codes(self):
        self.assertEqual(run_cli("validate", root=self.root).returncode, 0)
        self.build({"a": "x\n"}, {"loop": "@loop"})
        done = run_cli("validate", root=self.root)
        self.assertEqual(done.returncode, 1)
        self.assertIn("CIRCULAR_REDIRECT", done.stdout.decode("utf-8"))

    def test_usage_error_exit_code(self):
        self.assertEqual(run_cli("resolve", root=self.root).returncode, 2)

    def test_root_from_environment(self):
        done = run_cli("catalog", env={"DCR_ROOT": str(self.root)})
        self.assertIn("2 files", done.stdout.decode("utf-8"))

    def test_metrics_log_has_no_document_content(self):
        log = self.root.parent / "calls.jsonl"
        run_cli("resolve", "@both", root=self.root, env={"DCR_LOG": str(log)})
        run_cli("resolve", "ghost", root=self.root, env={"DCR_LOG": str(log)})
        records = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([record["status"] for record in records], ["success", "error"])
        self.assertEqual(records[0]["files_loaded"], 2)
        self.assertEqual(records[1]["codes"], ["UNKNOWN_FILE"])
        self.assertNotIn("Alpha", log.read_text(encoding="utf-8"))

    def test_output_is_identical_across_runs(self):
        first = run_cli("resolve", "@both", root=self.root).stdout
        self.assertEqual(first, run_cli("resolve", "@both", root=self.root).stdout)


class McpSession:
    """Minimal MCP client speaking newline-delimited JSON-RPC over stdio."""

    def __init__(self, root):
        self.process = subprocess.Popen(
            [sys.executable, "-m", "dcr", "--root", str(root), "mcp"],
            cwd=PROJECT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        self.next_id = 0

    def send_raw(self, line: bytes) -> dict:
        self.process.stdin.write(line + b"\n")
        self.process.stdin.flush()
        return json.loads(self.process.stdout.readline().decode("utf-8"))

    def notify(self, method: str) -> None:
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method}).encode() + b"\n")
        self.process.stdin.flush()

    def request(self, method: str, params: dict | None = None) -> dict:
        self.next_id += 1
        message = {"jsonrpc": "2.0", "id": self.next_id, "method": method}
        if params is not None:
            message["params"] = params
        reply = self.send_raw(json.dumps(message).encode("utf-8"))
        assert reply["id"] == self.next_id, reply
        return reply

    def close(self) -> int:
        self.process.stdin.close()
        code = self.process.wait(timeout=10)
        self.process.stdout.close()
        self.process.stderr.close()
        return code


class Mcp(RootCase):
    def setUp(self):
        super().setUp()
        self.build({"a": "Alpha é\n", "b": "Beta\n"}, {"both": "a b"})
        self.session = McpSession(self.root)
        self.addCleanup(self.session.close)

    def call(self, name: str, arguments: dict | None = None) -> dict:
        return self.session.request("tools/call", {"name": name, "arguments": arguments or {}})

    def test_handshake(self):
        reply = self.session.request(
            "initialize",
            {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}},
        )
        self.assertEqual(reply["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(reply["result"]["capabilities"], {"tools": {}})
        self.assertEqual(reply["result"]["serverInfo"]["name"], "dcr")
        self.session.notify("notifications/initialized")  # must not produce a reply
        self.assertEqual(self.session.request("ping")["result"], {})

    def test_unknown_protocol_version_falls_back(self):
        reply = self.session.request("initialize", {"protocolVersion": "1999-01-01", "capabilities": {}})
        self.assertEqual(reply["result"]["protocolVersion"], "2025-06-18")

    def test_only_two_tools_are_exposed(self):
        tools = self.session.request("tools/list")["result"]["tools"]
        self.assertEqual([tool["name"] for tool in tools], ["catalog", "resolve"])
        for tool in tools:
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertTrue(tool["description"])
        self.assertEqual(tools[1]["inputSchema"]["required"], ["sequence"])

    def test_resolve_matches_the_cli_byte_for_byte(self):
        result = self.call("resolve", {"sequence": "@both"})["result"]
        self.assertFalse(result["isError"])
        self.assertEqual(result["content"][0]["type"], "text")
        cli = run_cli("resolve", "@both", root=self.root).stdout.decode("utf-8")
        self.assertEqual(result["content"][0]["text"], cli)

    def test_catalog_levels_match_the_cli(self):
        for arguments, cli_args in (({}, []), ({"groups": ""}, []), ({"groups": "."}, ["."]), ({"groups": "*"}, ["--all"])):
            with self.subTest(arguments=arguments):
                text = self.call("catalog", arguments)["result"]["content"][0]["text"]
                self.assertEqual(text, run_cli("catalog", *cli_args, root=self.root).stdout.decode("utf-8"))
        reply = self.call("catalog", {"groups": "nowhere"})
        self.assertTrue(reply["result"]["isError"])
        self.assertIn("UNKNOWN_GROUP", reply["result"]["content"][0]["text"])
        self.assertEqual(self.call("catalog", {"groups": 3})["error"]["code"], -32602)

    def test_catalog_and_exclude(self):
        self.assertIn("@both", self.call("catalog")["result"]["content"][0]["text"])
        text = self.call("resolve", {"sequence": "@both", "exclude": "a"})["result"]["content"][0]["text"]
        self.assertIn("omitted (excluded): a", text)
        self.assertNotIn("Alpha", text)

    def test_resolution_failure_is_a_tool_error_not_a_protocol_error(self):
        reply = self.call("resolve", {"sequence": "ghost"})
        self.assertNotIn("error", reply)
        self.assertTrue(reply["result"]["isError"])
        self.assertIn("UNKNOWN_FILE", reply["result"]["content"][0]["text"])

    def test_protocol_errors(self):
        self.assertEqual(self.session.request("resources/list")["error"]["code"], -32601)
        self.assertEqual(self.call("nope")["error"]["code"], -32602)
        self.assertEqual(self.call("resolve", {})["error"]["code"], -32602)
        self.assertEqual(self.call("resolve", {"sequence": 12})["error"]["code"], -32602)
        self.assertEqual(self.session.send_raw(b"{not json")["error"]["code"], -32700)
        self.assertEqual(self.session.send_raw(b"[]")["error"]["code"], -32600)
        # The server is still alive after every error.
        self.assertEqual(self.session.request("ping")["result"], {})

    def test_server_stops_cleanly_on_end_of_input(self):
        self.session.request("ping")
        self.assertEqual(self.session.close(), 0)
        self.session.close = lambda: 0  # already closed; keep the cleanup harmless

    def test_changes_on_disk_are_seen_by_a_running_server(self):
        self.assertIn("Beta", self.call("resolve", {"sequence": "b"})["result"]["content"][0]["text"])
        self.write("files/b.md", "Gamma\n")
        text = self.call("resolve", {"sequence": "b"})["result"]["content"][0]["text"]
        self.assertIn("Gamma", text)
        self.assertNotIn("Beta", text)


class DemoCorpus(unittest.TestCase):
    """The corpus used for the second-agent experiment must itself be a valid base."""

    def test_is_valid(self):
        outcome = api.validate_base(DEMO_ROOT)
        self.assertTrue(outcome.ok, outcome.text)
        self.assertEqual(outcome.data["warnings"], [])

    def test_overview_is_smaller_than_the_full_catalog_and_hides_nothing(self):
        overview, full = api.catalog(DEMO_ROOT, overview=True), api.catalog(DEMO_ROOT, "*")
        # On this small base the saving is modest (group descriptions included); it grows with the base.
        self.assertLess(len(overview.text), len(full.text) * 0.7)
        self.assertTrue(all("description" in group for group in overview.data["groups"]))
        listed = [file_id for group in overview.data["groups"] for file_id in group["files"]]
        self.assertEqual(sorted(listed), sorted(item["id"] for item in full.data["files"]))  # nothing hidden
        self.assertEqual(overview.data["redirects"], full.data["redirects"])

    def test_meets_the_experiment_requirements(self):
        data = api.catalog(DEMO_ROOT, "*").data
        self.assertGreaterEqual(len(data["files"]), 12)
        self.assertGreaterEqual(len(data["redirects"]), 6)
        sequences = {item["id"]: item["sequence"] for item in data["redirects"]}
        self.assertTrue(any("@" in sequence for sequence in sequences.values()), "needs a nested redirect")
        overlap = api.plan_context(DEMO_ROOT, "@inventory @backend-change").data
        self.assertGreater(overlap["statistics"]["duplicates_removed"], 0, "needs a duplicate case")

    def test_tool_descriptions_stay_small(self):
        # Tool definitions are sent with every request: keep them cheap.
        self.assertLess(len(json.dumps(TOOLS, ensure_ascii=False).encode("utf-8")), 2000)


if __name__ == "__main__":
    unittest.main()
