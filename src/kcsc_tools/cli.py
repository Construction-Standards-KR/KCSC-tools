"""Command-line access to the KCSC archive."""

import argparse
import json
import sys

from .archive import Archive, ArchiveError


def _book_command(commands, name, help_text, *, revision=True):
    parser = commands.add_parser(name, help=help_text)
    parser.add_argument("book", help="Book code (e.g. KDS413030)")
    if revision:
        parser.add_argument("--revision", default="latest", help="Latest archived, ISO date, or full revision key")
    return parser


def _pagination(parser):
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=20)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="kcsc", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("search", help="Search book titles or codes")
    search.add_argument("query", nargs="?", default="")
    search.add_argument("--family", choices=["KDS", "KCS"])
    search.add_argument("--archived-only", action="store_true")
    _pagination(search)
    _book_command(commands, "revisions", "List known editions and archive availability", revision=False)
    show = _book_command(commands, "show", "Read a book or a numbered section as Markdown")
    show.add_argument("--section", help="Printed section number (e.g. 4.4.3.1 or A.1)")
    show.add_argument("--children", action="store_true", help="Include subsections")
    show.add_argument("--occurrence", type=int, help="Select a repeated printed section number by its 1-based position")
    show.add_argument("--json", action="store_true", help="Wrap Markdown with edition metadata and URLs")
    for name, meaning in (("keywords", "Read indexed terms"), ("references", "Read outgoing references")):
        sub = _book_command(commands, name, meaning)
        sub.add_argument("--ruleunit", help="Filter by an exact ruleunit identifier")
        _pagination(sub)
    diff = _book_command(commands, "diff", "Compare two archived Markdown editions", revision=False)
    diff.add_argument("older")
    diff.add_argument("newer")

    args = parser.parse_args(argv)
    # Preserve Korean text when stdout is redirected on Windows.
    if callable(configure := getattr(sys.stdout, "reconfigure", None)):
        configure(encoding="utf-8")
    archive = Archive()
    try:
        if args.command == "search":
            result = archive.search(args.query, args.family, archived_only=args.archived_only,
                                    offset=args.offset, limit=args.limit)
        elif args.command == "revisions":
            result = archive.revisions(args.book)
        elif args.command == "show":
            if not args.section and (args.children or args.occurrence is not None):
                raise ArchiveError("--children and --occurrence require --section.")
            result = archive.document(args.book, args.revision, section=args.section,
                                      include_children=args.children, occurrence=args.occurrence)
            if not args.json:
                sys.stdout.write(result["markdown"])
                return 0
        elif args.command == "diff":
            sys.stdout.write(archive.diff(args.book, args.older, args.newer))
            return 0
        else:
            result = archive.derived(args.book, args.command, args.revision, ruleunit=args.ruleunit,
                                     offset=args.offset, limit=args.limit)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except ArchiveError as exc:
        print(f"kcsc: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
