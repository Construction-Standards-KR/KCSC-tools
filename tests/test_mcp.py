import importlib.util
import os
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec("mcp"), "install the MCP extra for protocol tests")
class MCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_registration_and_validation(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        parameters = StdioServerParameters(command=sys.executable, args=["-m", "kcsc_tools.mcp_server"],
                                           env={"PYTHONPATH": os.environ.get("PYTHONPATH", "")})
        async with stdio_client(parameters) as (stdin, stdout), ClientSession(stdin, stdout) as client:
            await client.initialize()
            tools = (await client.list_tools()).tools
            self.assertEqual({tool.name for tool in tools}, {"search_standards", "list_revisions", "get_standard",
                                                           "get_keywords", "get_references"})
            self.assertTrue(all(tool.annotations.readOnlyHint and not tool.annotations.destructiveHint for tool in tools))
            self.assertTrue(all(tool.outputSchema is not None for tool in tools))
            result = await client.call_tool("get_standard", {"book": "../not-a-book"})
            self.assertTrue(result.isError)
