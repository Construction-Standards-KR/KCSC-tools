"""Local stdio MCP access to the same read-only archive client as the CLI."""

from typing import Annotated, Any

from .archive import Archive, ArchiveError

try:
    from mcp.server.fastmcp import FastMCP
    from mcp.types import ToolAnnotations
    from pydantic import Field
except ImportError:
    raise SystemExit("Install the MCP extra: kcsc-tools[mcp].") from None


mcp = FastMCP("KCSC Construction Standards Archive")
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True)
PageSize = Annotated[int, Field(ge=1, le=50)]
Offset = Annotated[int, Field(ge=0)]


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
                 max_chars: Annotated[int, Field(ge=1000, le=60000)] = 18000) -> dict[str, Any]:
    """Read an archived book or a printed section. Long output is marked truncated; request a narrower section."""
    if section is None and (include_children or occurrence is not None):
        raise ArchiveError("Pass a printed section number with include_children or occurrence.")
    value = Archive().document(book, revision, section=section, include_children=include_children, occurrence=occurrence)
    markdown = value["markdown"]
    return {**value, "markdown": markdown[:max_chars], "total_chars": len(markdown), "truncated": len(markdown) > max_chars}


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
