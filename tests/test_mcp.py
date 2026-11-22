"""Protocol-level tests for the MCP server (no database needed)."""
from __future__ import annotations

import unittest

from levi_engine import mcp


class McpTests(unittest.TestCase):
    def test_initialize_includes_agent_instructions(self):
        result = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        body = result["result"]
        self.assertIn("instructions", body)
        self.assertIn("Never invent citations", body["instructions"])
        self.assertIn("Current local user", body["instructions"])
        self.assertIn("levi_whoami", body["instructions"])
        self.assertIn("prompts", body["capabilities"])
        self.assertIn("tools", body["capabilities"])

    def test_tools_and_prompts_are_advertised(self):
        tools = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {t["name"] for t in tools["result"]["tools"]}
        self.assertEqual(len(names), len(tools["result"]["tools"]))
        self.assertIn("levi_overview", names)
        self.assertIn("levi_sefirot_path", names)
        self.assertIn("levi_sefirot_review", names)
        self.assertIn("levi_sefirot_unlink", names)
        self.assertIn("levi_backup", names)
        self.assertIn("levi_sefirot_scan", names)
        self.assertIn("levi_sefirot_threads", names)
        self.assertIn("levi_sefirot_mesh", names)
        self.assertIn("levi_whoami", names)
        self.assertIn("levi_user_notebook", names)
        self.assertIn("levi_user_remember", names)
        self.assertEqual(len(names), 37)
        context_tool = next(t for t in tools["result"]["tools"] if t["name"] == "levi_context")
        self.assertIn("format", context_tool["inputSchema"]["properties"])
        prompts = mcp.handle({"jsonrpc": "2.0", "id": 3, "method": "prompts/list"})
        prompt_names = {p["name"] for p in prompts["result"]["prompts"]}
        self.assertIn("study_passage", prompt_names)
        self.assertIn("recall_notebook", prompt_names)

    def test_prompt_gets_a_clean_workflow(self):
        result = mcp.handle({
            "jsonrpc": "2.0", "id": 4, "method": "prompts/get",
            "params": {"name": "study_passage", "arguments": {"ref": "John 1:1"}},
        })
        text = result["result"]["messages"][0]["content"]["text"]
        self.assertIn("John 1:1", text)
        self.assertIn("levi_context", text)
        self.assertIn("levi_sefirot_recall", text)
        self.assertIn("Never invent a citation", text)

    def test_unknown_prompt_is_a_clear_error(self):
        result = mcp.handle({
            "jsonrpc": "2.0", "id": 5, "method": "prompts/get",
            "params": {"name": "does_not_exist"},
        })
        self.assertEqual(result["error"]["code"], -32602)
        self.assertIn("Unknown prompt", result["error"]["message"])


if __name__ == "__main__":
    unittest.main()
