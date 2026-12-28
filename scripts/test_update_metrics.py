from copy import deepcopy
import json
import re
import unittest

from update_metrics import ROOT, count_tests, validate, vitrine_operation


class RevisionStub:
    def __init__(self, files):
        self.files = files

    def matching(self, pattern):
        return sorted(path for path in self.files if re.fullmatch(pattern, path))

    def read(self, path):
        return self.files[path]


def snapshot(day, rows):
    return json.dumps({
        "date": day,
        "posts": rows,
        "by_channel": {"telegram": sum(row["status"] == "sent" for row in rows)},
        "totals": {
            "posts_sent": sum(row["status"] == "sent" for row in rows),
            "posts_failed": sum(row["status"] == "failed" for row in rows),
            "unique_products": len({row["item_id"] for row in rows if row["status"] == "sent" and row["item_id"]}),
        },
    })


class MetricsTests(unittest.TestCase):
    def test_test_definitions_exclude_fixtures_and_skip_calls(self):
        revision = RevisionStub({
            "tests/test_sample.py": "class TestSample:\n    async def test_async(self): pass\n",
            "tests/conftest.py": "def test_helper(): pass\n",
            "qa/e2e/playwright/example.spec.js": "test('case', () => {\n  test.skip(true);\n});",
        })
        result = count_tests(revision, "vitrine")
        self.assertEqual(result["pytest"], {"files": 1, "definitions": 1})
        self.assertEqual(result["playwright"], {"files": 1, "definitions": 1})
        self.assertEqual(result["node"], {"files": 0, "definitions": 0})

    def test_snapshot_aggregation_deduplicates_and_counts_gaps(self):
        sent = {"status": "sent", "channel": "telegram", "item_id": 7}
        missing = {**sent, "item_id": None}
        failed = {"status": "failed"}
        revision = RevisionStub({
            "monitoring/data/2026-12-01.json": snapshot("2026-12-01", [sent, failed]),
            "monitoring/data/2026-12-03.json": snapshot("2026-12-03", [sent, missing, {"status": "ready"}]),
        })
        self.assertEqual(vitrine_operation(revision), {
            "snapshots": 2, "range": ["2026-12-01", "2026-12-03"], "missing_days": 1,
            "sent": 3, "failed": 1, "channels": {"telegram": 3}, "unique_items": 1,
            "without_id": 1, "failure_rate_bps": 2500,
        })

    def test_empty_snapshots_have_no_range_or_rate(self):
        result = vitrine_operation(RevisionStub({}))
        self.assertEqual(result["range"], [])
        self.assertIsNone(result["failure_rate_bps"])
        self.assertEqual(result["channels"], {})

    def test_inconsistent_snapshot_is_not_published(self):
        rows = [{"status": "sent", "channel": "not-a-public-channel", "item_id": 7}]
        revision = RevisionStub({"monitoring/data/2026-12-01.json": snapshot("2026-12-01", rows)})
        with self.assertRaises(ValueError):
            vitrine_operation(revision)

    def test_public_data_rejects_invalid_totals_and_unexpected_fields(self):
        data = json.loads((ROOT / "data" / "metrics.json").read_text(encoding="utf-8"))
        validate(data)
        for field, value in (("sent", -1), ("failure_rate_bps", -1), ("missing_days", 10000000),
                             ("unexpected", "not part of the public schema")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                invalid = deepcopy(data)
                invalid["vitrine"]["operation"][field] = value
                validate(invalid)


if __name__ == "__main__":
    unittest.main()
