"""Local stdio MCP access to the same read-only archive client as the CLI."""

from base64 import b64encode
from io import BytesIO
import json
import re
from typing import Annotated, Any

from .archive import IMAGE_NAME, MAX_IMAGE_BYTES, RAW, Archive, ArchiveError, page

try:
    from mcp.server.fastmcp import FastMCP
    from mcp.types import CallToolResult, ImageContent, TextContent, ToolAnnotations
    from PIL import Image
    from pydantic import Field
except ImportError:
    raise SystemExit("Install the MCP extra: kcsc-tools[mcp].") from None


mcp = FastMCP("KCSC Construction Standards Archive")
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True)
PageSize = Annotated[int, Field(ge=1, le=50)]
Offset = Annotated[int, Field(ge=0)]
ImageLimit = Annotated[int, Field(ge=0, le=8, description="Images per response. Use 0 for text only.")]
IMAGE_BASE = RAW + "assets/"
IMAGE_TAG = re.compile(rf'<img\b[^>]*\bsrc="{re.escape(IMAGE_BASE)}({IMAGE_NAME})"')


def _image_content(archive: Archive, name: str) -> ImageContent:
    original = archive.image(name)
    image_format = "PNG" if name.endswith(".png") else "GIF"
    try:
        with Image.open(BytesIO(original), formats=(image_format,)) as image:
            if image.width * image.height > 10_000_000:
                raise ArchiveError("Archive image exceeds the pixel limit.")
            if image_format == "PNG":
                image.verify()
                png = original
            else:
                converted = BytesIO()
                image.save(converted, format="PNG")
                png = converted.getvalue()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ArchiveError("Archive image could not be decoded.") from exc
    if len(png) > MAX_IMAGE_BYTES:
        raise ArchiveError("PNG exceeds the image attachment size limit.")
    return ImageContent(type="image", mimeType="image/png", data=b64encode(png).decode("ascii"))


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def search_standards(query: str = "", family: str | None = None, archived_only: bool = False,
                     offset: Offset = 0, limit: PageSize = 20) -> dict[str, Any]:
    """Search the KDS/KCS inventory by Korean title or book code, not full text."""
    return Archive().search(query, family, archived_only=archived_only, offset=offset, limit=limit)


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def list_revisions(book: str) -> dict[str, Any]:
    """List known editions and identify which bodies are actually archived."""
    return Archive().revisions(book)


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def get_standard(book: str, section: str | None = None, revision: str = "latest",
                 include_children: bool = False, occurrence: int | None = None,
                 max_chars: Annotated[int, Field(ge=1000, le=60000)] = 18000,
                 image_offset: Offset = 0, image_limit: ImageLimit = 4) -> Annotated[CallToolResult, dict[str, Any]]:
    """Read an archived book or section and attach referenced images as PNGs.

    Request a narrower section when truncated. Use images.next_offset to fetch more images
    from the same excerpt. HTML tables remain in the Markdown.
    """
    if section is None and (include_children or occurrence is not None):
        raise ArchiveError("Pass a printed section number with include_children or occurrence.")
    archive = Archive()
    value = archive.document(book, revision, section=section, include_children=include_children, occurrence=occurrence)
    markdown = value["markdown"]
    excerpt = markdown[:max_chars]
    names = list(dict.fromkeys(IMAGE_TAG.findall(excerpt)))
    image_page = page(names, image_offset, image_limit)
    items = []
    attachments = []
    for name in image_page["items"]:
        item = {"url": IMAGE_BASE + name}
        try:
            attachment = _image_content(archive, name)
        except ArchiveError as exc:
            item["error"] = str(exc)
        else:
            item["content_index"] = len(attachments) + 1
            attachments.append(attachment)
        items.append(item)
    payload = {
        **value,
        "markdown": excerpt,
        "total_chars": len(markdown),
        "truncated": len(markdown) > max_chars,
        "images": {**image_page, "items": items, "next_offset": image_page["next_offset"] if image_limit else None},
    }
    text = TextContent(type="text", text=json.dumps(payload, ensure_ascii=False, indent=2))
    return CallToolResult(content=[text, *attachments], structuredContent=payload)


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def get_keywords(book: str, ruleunit: str | None = None, revision: str = "latest",
                 offset: Offset = 0, limit: PageSize = 20) -> dict[str, Any]:
    """Read already published keywords. Filter by exact ruleunit code or paginate a book."""
    return Archive().derived(book, "keywords", revision, ruleunit=ruleunit, offset=offset, limit=limit)


@mcp.tool(annotations=READ_ONLY, structured_output=True)
def get_references(book: str, ruleunit: str | None = None, revision: str = "latest",
                   offset: Offset = 0, limit: PageSize = 20) -> dict[str, Any]:
    """Read outgoing section, table, figure and equation links, with unresolved citations listed separately."""
    return Archive().derived(book, "references", revision, ruleunit=ruleunit, offset=offset, limit=limit)


def main():
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
