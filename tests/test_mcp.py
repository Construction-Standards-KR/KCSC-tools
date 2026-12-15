from base64 import b64decode
from hashlib import sha256
import importlib.util
from io import BytesIO
import json
import os
import sys
import unittest
from unittest.mock import Mock, patch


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

    def test_get_standard_attaches_verified_images_and_keeps_markdown(self):
        from PIL import Image

        from kcsc_tools.archive import Archive, RAW
        from kcsc_tools.mcp_server import get_standard

        original = BytesIO()
        with Image.new("RGB", (3, 2), "red") as image:
            image.save(original, format="GIF")
        gif = original.getvalue()
        valid = sha256(gif).hexdigest() + ".gif"
        invalid = "0" * 64 + ".gif"
        base = RAW + "assets/"
        markdown = (
            "<table><tr><td>Value</td></tr></table>\n"
            f'<img src="{base}{valid}">\n'
            f'<img src="{base}{valid}">\n'
            '<img src="https://example.com/external.png">\n'
            f'<img src="{base}{invalid}">\n'
        )
        archive = Archive(read=Mock(return_value=gif))
        with patch("kcsc_tools.mcp_server.Archive", return_value=archive), patch.object(
            archive, "document", return_value={"markdown": markdown}
        ):
            result = get_standard("KDS413030", image_limit=1)
            next_offset = result.structuredContent["images"]["next_offset"]
            failed = get_standard("KDS413030", image_offset=next_offset, image_limit=1)
            text_only = get_standard("KDS413030", image_limit=0)

        self.assertEqual(json.loads(result.content[0].text), result.structuredContent)
        self.assertEqual(result.structuredContent["markdown"], markdown)
        self.assertEqual(result.structuredContent["images"]["total"], 2)
        self.assertEqual(result.structuredContent["images"]["items"][0]["content_index"], 1)
        self.assertEqual(next_offset, 1)
        self.assertEqual([block.type for block in result.content], ["text", "image"])
        self.assertEqual(result.content[1].mimeType, "image/png")
        with Image.open(BytesIO(b64decode(result.content[1].data))) as decoded:
            self.assertEqual(decoded.format, "PNG")
            self.assertEqual(decoded.size, (3, 2))

        self.assertEqual([block.type for block in failed.content], ["text"])
        self.assertIn("checksum mismatch", failed.structuredContent["images"]["items"][0]["error"])
        self.assertEqual([block.type for block in text_only.content], ["text"])
        self.assertIsNone(text_only.structuredContent["images"]["next_offset"])
