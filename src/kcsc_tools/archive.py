"""Shared read-only archive client for the CLI and MCP transports."""

from datetime import date
from difflib import unified_diff
from functools import lru_cache
from hashlib import sha256
import json
import re
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


REPO = "Construction-Standards-KR/KCSC"
RAW = f"https://raw.githubusercontent.com/{REPO}/main/data/"
WEB = f"https://github.com/{REPO}/blob/main/data/"
BOOK = re.compile(r"(?:KDS|KCS)[0-9]{6}")
RULEUNIT = re.compile(r"(?:KDS|KCS)[0-9]{6}_[A-Z0-9]+(?:_[A-Z0-9]+)*")
REVISION = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]+")
SECTION_NUMBER = r"(?:[A-Z](?:\.[0-9]+)*|[0-9]+(?:\.[0-9]+)*)"
HEADING = re.compile(r"^(#{2,6})[ \t]+(.*)$")
NUMBERED = re.compile(rf"^({SECTION_NUMBER})\.?(?=\s|$)")
ASSET = re.compile(r'(<img\b[^>]*\bsrc=")\.\./\.\./\.\./assets/([0-9a-f]{64}\.[a-z]+)(")', re.I)
IMAGE_NAME = r"[0-9a-f]{64}\.(?:gif|png)"
MAX_BYTES = 32 * 1024 * 1024
MAX_IMAGE_BYTES = 1024 * 1024


class ArchiveError(Exception):
    """A user-facing archive or query error."""


class Missing(ArchiveError):
    """A public archive path does not exist."""


def fetch(path):
    max_bytes = MAX_IMAGE_BYTES if path.startswith("assets/") else MAX_BYTES
    try:
        with urlopen(Request(RAW + path, headers={"User-Agent": "kcsc-tools/0.1"}), timeout=25) as handle:
            value = handle.read(max_bytes + 1)
    except HTTPError as exc:
        if exc.code == 404:
            raise Missing(f"Archive path not found: {path}") from None
        raise ArchiveError(f"Public archive request failed (HTTP {exc.code}).") from None
    except (URLError, OSError):
        raise ArchiveError("Could not reach the public KCSC archive.") from None
    if len(value) > max_bytes:
        raise ArchiveError("Archive file exceeds the client size limit.")
    return value


def compact(value):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value)).upper()


def book_code(value):
    code = compact(value)
    if not BOOK.fullmatch(code):
        raise ArchiveError("Use a book code such as KDS 41 30 30 or KCS312010.")
    return code


def revision_selector(value):
    if value in (None, "", "latest"):
        return "latest"
    selected = value.strip()
    if REVISION.fullmatch(selected) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", selected):
        try:
            date.fromisoformat(selected[:10])
        except ValueError:
            pass
        else:
            return selected
    raise ArchiveError("Use 'latest', an ISO date, or a full revision key such as 2022-10-11-5013.")


def validate_page(offset, limit):
    if not 0 <= offset or not 1 <= limit <= 500:
        raise ArchiveError("Use offset >= 0 and a page size between 1 and 500.")


def page(records, offset, limit):
    return {"total": len(records), "offset": offset, "limit": limit,
            "next_offset": offset + limit if offset + limit < len(records) else None,
            "items": records[offset:offset + limit]}


def section_slice(markdown, section, *, include_children=False, occurrence=None):
    number = section.strip().removesuffix(".").upper()
    if not re.fullmatch(SECTION_NUMBER, number):
        raise ArchiveError("Use a printed section number such as 4.4.3.1 or A.1.")
    lines = markdown.splitlines()
    headings = [(i, len(m[1]), m[2]) for i, line in enumerate(lines) if (m := HEADING.match(line))]
    matches = [(i, depth, title) for i, depth, title in headings
               if (m := NUMBERED.match(title)) and m[1] == number]
    if not matches:
        raise ArchiveError(f"Printed section {number} was not found in this edition.")
    if occurrence is None and len(matches) > 1:
        positions = ", ".join(str(i + 1) for i, _, _ in matches)
        raise ArchiveError(f"Section {number} occurs at lines {positions}; specify an occurrence (1-{len(matches)}).")
    selected = 1 if occurrence is None else occurrence
    if not 1 <= selected <= len(matches):
        raise ArchiveError(f"Occurrence must be between 1 and {len(matches)}.")
    start, depth, title = matches[selected - 1]
    end = len(lines)
    for i, next_depth, next_title in headings:
        if i <= start:
            continue
        next_number = NUMBERED.match(next_title)
        child = bool(next_number and next_number[1].startswith(number + "."))
        if not include_children or (next_depth <= depth and not child):
            end = i
            break
    return {"section": number, "heading": title, "line": start + 1, "occurrence": selected,
            "markdown": "\n".join(lines[start:end]).rstrip() + "\n"}


class Archive:
    def __init__(self, read=fetch):
        self._read = lru_cache(maxsize=12)(read)

    def _json(self, path):
        return json.loads(self._read(path))

    def _inventory(self):
        return self._json("_inventory/api_tracking.json")["books"]

    def _base(self, book):
        return f"{book[:3]}/{book}"

    def _index(self, book):
        try:
            result = self._json(self._base(book) + "/index.json")
        except Missing:
            return None
        if book_code(result["code"]) != book:
            raise ArchiveError("The archive index identifies a different book.")
        return result

    def search(self, query="", family=None, *, archived_only=False, offset=0, limit=20):
        validate_page(offset, limit)
        if family is not None and family.upper() not in {"KCS", "KDS"}:
            raise ArchiveError("Family must be KDS or KCS.")
        matches = []
        needle = compact(query)
        for code, record in sorted(self._inventory().items()):
            listing, status = record["listing"], record["status"]
            name = listing.get("name", "")
            if (family and not code.startswith(family.upper())) or (archived_only and status != "archived"):
                continue
            if needle not in code and needle not in compact(name):
                continue
            matches.append({"book": code, "code": listing["code"], "name": name, "status": status})
        return page(matches, offset, limit)

    def revisions(self, book):
        code = book_code(book)
        record = self._inventory().get(code)
        index = self._index(code)
        if record is None and index is None:
            raise ArchiveError(f"Book not found: {code}.")
        record = record or {}
        entries = {r["key"]: r for r in index["revisions"]} if index else {}
        history = {f"{r['revision_date']}-{r['source_id']}": r for r in record.get("history", [])}
        result = []
        for key in sorted(entries.keys() | history.keys(), reverse=True):
            entry = (entries.get(key) or history[key]).copy()
            result.append({"key": key, "revision_date": entry["revision_date"],
                           "source_id": entry["source_id"], "archived": key in entries,
                           **({"source_url": entry["source_url"]} if "source_url" in entry else {})})
        return {"book": code, "status": record.get("status"), "reason": record.get("reason"),
                "latest_archived": index["latest_key"] if index else None, "revisions": result}

    def _resolve(self, book, revision):
        code, selected = book_code(book), revision_selector(revision)
        index = self._index(code)
        entries = index["revisions"] if index else []
        if selected == "latest":
            rows = [row for row in entries if row["key"] == index["latest_key"]]
        else:
            rows = [row for row in entries if row["key"] == selected or row["revision_date"] == selected]
        if not rows:
            record = self._inventory().get(code)
            if record is None and not index:
                raise ArchiveError(f"Book not found: {code}.")
            why = (record or {}).get("reason")
            suffix = f" ({why})" if why and not entries else ""
            raise ArchiveError(f"Edition '{selected}' is not archived for {code}{suffix}. Check revisions.")
        if len(rows) > 1:
            raise ArchiveError("More than one edition matches this date; use the full revision key.")
        row = rows[0]
        if not REVISION.fullmatch(row["key"]):
            raise ArchiveError("Invalid revision key in the archive index.")
        return code, row

    def _verified(self, code, entry, kind):
        base = f"{self._base(code)}/revisions/{entry['key']}"
        if kind == "markdown":
            path, digest = base + ".md", entry.get("markdown_sha256")
        else:
            path, digest = base + f".{kind}.json", entry.get("derived_sha256", {}).get(kind)
        if not digest:
            raise ArchiveError(f"No {kind} file is indexed for this edition.")
        value = self._read(path)
        if sha256(value).hexdigest() != digest:
            raise ArchiveError(f"Archive checksum mismatch for {kind}; retry after publication finishes.")
        return value.decode("utf-8"), WEB + path

    def document(self, book, revision=None, *, section=None, include_children=False, occurrence=None):
        code, entry = self._resolve(book, revision)
        markdown, url = self._verified(code, entry, "markdown")
        payload = (section_slice(markdown, section, include_children=include_children, occurrence=occurrence)
                   if section else {"markdown": markdown})
        payload["markdown"] = ASSET.sub(lambda match: match[1] + RAW + "assets/" + match[2] + match[3],
                                        payload["markdown"])
        return {"book": code, "revision": entry["key"], "archive_url": url,
                "source_url": entry.get("source_url"), **payload}

    def image(self, name):
        if not re.fullmatch(IMAGE_NAME, name):
            raise ArchiveError("Invalid archive image name.")
        value = self._read(f"assets/{name}")
        if sha256(value).hexdigest() != name.split(".", 1)[0]:
            raise ArchiveError("Archive image checksum mismatch.")
        return value

    def diff(self, book, older, newer):
        code, first = self._resolve(book, older)
        _, second = self._resolve(code, newer)
        a, _ = self._verified(code, first, "markdown")
        b, _ = self._verified(code, second, "markdown")
        return "".join(unified_diff(a.splitlines(keepends=True), b.splitlines(keepends=True),
                                    fromfile=first["key"], tofile=second["key"]))

    def derived(self, book, kind, revision=None, *, ruleunit=None, offset=0, limit=20):
        validate_page(offset, limit)
        if kind not in ("keywords", "references"):
            raise ArchiveError("Derived data must be keywords or references.")
        code, entry = self._resolve(book, revision)
        if ruleunit is not None:
            ruleunit = compact(ruleunit)
            if not RULEUNIT.fullmatch(ruleunit) or not ruleunit.startswith(code + "_"):
                raise ArchiveError(f"Provide a complete ruleunit code belonging to {code}.")
        raw, url = self._verified(code, entry, kind)
        data = json.loads(raw)
        if data["revision"]["book"] != code or data["revision"]["key"] != entry["key"]:
            raise ArchiveError("The derived file identifies a different book or edition.")
        common = {"book": code, "revision": entry["key"], "archive_url": url, "ruleunit": ruleunit}
        if kind == "keywords":
            rows = [row for row in data["sections"] if ruleunit is None or row["code"] == ruleunit]
            if ruleunit and not rows:
                raise ArchiveError(f"Ruleunit {ruleunit} does not exist in this edition's index.")
            return {**common, "extractor": data["extractor"], "sections": page(rows, offset, limit)}
        return {**common, **{k: page([row for row in data[k] if ruleunit is None or row["source_code"] == ruleunit],
                                     offset, limit) for k in ("edges", "unresolved")}}
