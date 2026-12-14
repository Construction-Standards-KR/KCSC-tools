from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import unittest
from unittest.mock import patch

from kcsc_tools import cli
from kcsc_tools.archive import Archive, ArchiveError, Missing, RAW, section_slice


BOOK = "KDS413030"
RULEUNIT = BOOK + "_0404_01"
KEY = "2022-10-11-5013"
OLD = "2020-02-03-50"
PATH = f"KDS/{BOOK}"
BODY = ("# Book\n\n## 4. Plan\n\n### 4.4 Scope\n\nNote\n\n"
        f'<img src="../../../assets/{"0" * 64}.gif">\n\n'
        "#### 4.4.1 Child\n\nChild body\n\n### 4.5 Limits\n\nOther\n")
REV = {"book": BOOK, "key": KEY}


def encode(value):
    return json.dumps(value, ensure_ascii=False).encode()


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        keywords = encode({"revision": REV, "extractor": "test", "sections": [
            {"code": RULEUNIT, "keywords": ["\uc124\uacc4"]}, {"code": BOOK + "_0405", "keywords": []}]})
        refs = encode({"revision": REV, "edges": [{"source_code": RULEUNIT, "target": {"code": BOOK + "_0405"}}],
                       "unresolved": [{"source_code": RULEUNIT, "reason": "target_revision_not_available"}]})
        old_body = BODY.replace("Note", "Old note").encode()
        index = {"code": "KDS 41 30 30", "latest_key": KEY, "revisions": [
            {"key": OLD, "source_id": 50, "revision_date": OLD[:10], "markdown_sha256": sha256(old_body).hexdigest()},
            {"key": KEY, "source_id": 5013, "revision_date": KEY[:10], "markdown_sha256": sha256(BODY.encode()).hexdigest(),
             "derived_sha256": {"keywords": sha256(keywords).hexdigest(), "references": sha256(refs).hexdigest()}},
        ]}
        self.data = {
            "_inventory/api_tracking.json": encode({"books": {
                BOOK: {"listing": {"code": "KDS 41 30 30", "name": "\ub0c9\uac04\uc131\ud615\uac15"}, "status": "archived",
                       "history": [{"source_id": 5, "revision_date": "2018-02-03"}]},
                "KCS312010": {"listing": {"code": "KCS 31 20 10", "name": "Painting"}, "status": "compiler_review",
                              "reason": "intact source required", "history": [{"source_id": 5922, "revision_date": "2026-02-23"}]},
            }}),
            f"{PATH}/index.json": encode(index),
            f"{PATH}/revisions/{KEY}.md": BODY.encode(),
            f"{PATH}/revisions/{OLD}.md": old_body,
            f"{PATH}/revisions/{KEY}.keywords.json": keywords,
            f"{PATH}/revisions/{KEY}.references.json": refs,
        }

        def read(path):
            if path not in self.data:
                raise Missing(path)
            return self.data[path]

        self.archive = Archive(read)

    def test_code_and_korean_name_search(self):
        self.assertEqual(self.archive.search("kds 41 30 30")["items"][0]["book"], BOOK)
        self.assertEqual(self.archive.search("\ub0c9\uac04 \uc131\ud615")["total"], 1)
        result = self.archive.search(archived_only=True, limit=1)
        self.assertEqual([row["book"] for row in result["items"]], [BOOK])
        self.assertIsNone(result["next_offset"])
        with self.assertRaises(ArchiveError):
            self.archive.search(limit=0)

    def test_revisions_report_unpublished_bodies(self):
        revisions = self.archive.revisions(BOOK)
        self.assertEqual(revisions["latest_archived"], KEY)
        self.assertEqual([(r["key"], r["archived"]) for r in revisions["revisions"]],
                         [(KEY, True), (OLD, True), ("2018-02-03-5", False)])
        with self.assertRaisesRegex(ArchiveError, "intact source required"):
            self.archive.document("KCS312010")
        with self.assertRaisesRegex(ArchiveError, "not archived"):
            self.archive.document(BOOK, "2018-02-03")

    def test_section_reads_only_its_own_body_and_rewrites_asset(self):
        doc = self.archive.document("kds 41 30 30", "2022-10-11", section="4.4")
        self.assertEqual(doc["revision"], KEY)
        self.assertIn(RAW + "assets/", doc["markdown"])
        self.assertNotIn("Child body", doc["markdown"])
        children = self.archive.document(BOOK, section="4.4", include_children=True)["markdown"]
        self.assertIn("Child body", children)
        self.assertNotIn("Other", children)

    def test_repeated_numbers_are_not_resolved_by_default(self):
        markdown = "## 1. First\nbody\n## Appendix\n## 1. Second\nother\n"
        with self.assertRaisesRegex(ArchiveError, "lines 1, 4"):
            section_slice(markdown, "1")
        self.assertEqual(section_slice(markdown, "1", occurrence=2)["heading"], "1. Second")
        self.assertIn("4.1.1.1.1 Detail", section_slice("###### 4.1.1.1 Main\n###### 4.1.1.1.1 Detail\n"
                      "###### 4.1.1.2 Next\n", "4.1.1.1", include_children=True)["markdown"])

    def test_same_date_is_ambiguous_until_full_key_is_used(self):
        index = json.loads(self.data[f"{PATH}/index.json"])
        index["revisions"].append(index["revisions"][-1] | {"key": "2022-10-11-5014", "source_id": 5014})
        self.data[f"{PATH}/index.json"] = encode(index)
        with self.assertRaisesRegex(ArchiveError, "full revision key"):
            self.archive.document(BOOK, "2022-10-11")
        self.assertEqual(self.archive.document(BOOK, KEY)["revision"], KEY)

    def test_keywords_pagination_and_reference_status(self):
        terms = self.archive.derived(BOOK, "keywords", limit=1)["sections"]
        self.assertEqual((terms["total"], terms["next_offset"], terms["items"][0]["code"]), (2, 1, RULEUNIT))
        links = self.archive.derived(BOOK, "references", ruleunit=RULEUNIT)
        self.assertEqual(links["edges"]["total"], 1)
        self.assertEqual(links["unresolved"]["total"], 1)
        with self.assertRaisesRegex(ArchiveError, "belonging"):
            self.archive.derived(BOOK, "references", ruleunit="KCS312010_01")

    def test_digest_validation(self):
        self.data[f"{PATH}/revisions/{KEY}.md"] = b"unexpected content"
        with self.assertRaisesRegex(ArchiveError, "checksum mismatch"):
            self.archive.document(BOOK)
        self.data[f"{PATH}/revisions/{KEY}.references.json"] = b"{}"
        with self.assertRaisesRegex(ArchiveError, "checksum mismatch"):
            self.archive.derived(BOOK, "references")

    def test_rejects_path_components_and_invalid_dates(self):
        with self.assertRaises(ArchiveError):
            self.archive.document("KDS413030/../../assets")
        with self.assertRaisesRegex(ArchiveError, "ISO date"):
            self.archive.document(BOOK, "2026-02-30")

    def test_cli_json_and_error_exit(self):
        with patch.object(cli, "Archive", return_value=self.archive), redirect_stdout(StringIO()) as out:
            self.assertEqual(cli.main(["show", BOOK, "--section", "4.4", "--json"]), 0)
            self.assertEqual(json.loads(out.getvalue())["section"], "4.4")
        with patch.object(cli, "Archive", return_value=self.archive), redirect_stderr(StringIO()) as err:
            self.assertEqual(cli.main(["show", BOOK, "--revision", "2018-02-03"]), 1)
            self.assertIn("not archived", err.getvalue())

    def test_diff_uses_exact_editions(self):
        result = self.archive.diff(BOOK, OLD, KEY)
        self.assertIn("-Old note\n+Note", result)
        self.assertTrue(result.startswith(f"--- {OLD}\n+++ {KEY}\n"))
