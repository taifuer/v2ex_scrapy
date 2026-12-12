import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scripts.audit_title_keyword_candidates import collect_candidates


LOCAL_TIMEZONE = timezone(timedelta(hours=8))


def timestamp(period: str) -> int:
    return int(
        datetime.strptime(f"{period}-15", "%Y-%m-%d")
        .replace(tzinfo=LOCAL_TIMEZONE)
        .timestamp()
    )


class KeywordCandidateAuditTests(unittest.TestCase):
    def test_review_is_independent_of_publication_thresholds_and_deduplicates_families(self):
        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / "source.sqlite"
            cache_path = Path(directory) / "tokens.sqlite"
            with sqlite3.connect(source_path) as db, sqlite3.connect(cache_path) as cache:
                db.execute("CREATE TABLE topic (id INTEGER PRIMARY KEY, author, title, node, create_at, clicks)")
                cache.execute("CREATE TABLE title_tokens (topic_id INTEGER PRIMARY KEY, tokens)")
                for i in range(9):
                    period = "2026-06" if i == 0 else "2026-08" if i == 8 else "2026-07"
                    node = "promotions" if i == 7 else f"n{i % 3}"
                    db.execute("INSERT INTO topic VALUES (?, ?, ?, ?, ?, ?)", (
                        i, f"author{i}", "B 站 B站 MBP ssd 新实体 https://example.com/Ubuntu",
                        node, timestamp(period), -1 if i == 6 else 1,
                    ))
                    cache.execute("INSERT INTO title_tokens VALUES (?, ?)", (
                        i, json.dumps(["MacBook Pro", "Ssd", "新实体"]),
                    ))
            audit, coverage = {}, {}
            rows = collect_candidates(
                source_path, cache_path, {"SSD", "Bilibili", "MacBook", "MacBook Pro", "Ubuntu"},
                set(), "2026-07", 20, 15, 3, 20, coverage,
                member_families={"MacBook Pro": "MacBook"},
                aliases={"Bilibili": ["b 站", "b站"], "MacBook Pro": ["mbp"]},
                grouped_terms={"MacBook", "MacBook Pro"}, review=audit,
            )
            self.assertEqual(rows, [])
            self.assertEqual(coverage["indexed_term_assignments"], 12)
            self.assertEqual(audit["case_variants"], [{"variant": "Ssd", "term": "SSD", "titles": 6}])
            self.assertEqual({r["term"]: r["titles"] for r in audit["literal_misses"]}, {"Bilibili": 5, "SSD": 5})
            self.assertEqual({r["term"] for r in audit["ungrouped"]}, {"SSD", "Bilibili", "Ubuntu"})
            self.assertIn({"term": "新实体", "previous_3m": 1, "first_seen": "2026-06",
                           "titles": 5, "ids": [3, 4, 5]}, audit["rising_unindexed"])

    def test_candidate_metrics_cover_change_concentration_and_overlap(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source_path = Path(temp_dir) / "source.sqlite"
            cache_path = Path(temp_dir) / "tokens.sqlite"
            source = sqlite3.connect(source_path)
            source.execute(
                """
                CREATE TABLE topic (
                    id INTEGER PRIMARY KEY,
                    author TEXT,
                    title TEXT,
                    node TEXT,
                    create_at INTEGER,
                    clicks INTEGER
                )
                """
            )
            source.executemany(
                "INSERT INTO topic VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (1, "alice", "current one", "n1", timestamp("2026-07"), 1),
                    (2, "bob", "current two", "n2", timestamp("2026-06"), 1),
                    (3, "carol", "previous", "n3", timestamp("2025-07"), 1),
                    (4, "dave", "denominator", "n4", timestamp("2026-05"), 1),
                ],
            )
            source.commit()
            source.close()

            cache = sqlite3.connect(cache_path)
            cache.execute(
                "CREATE TABLE title_tokens (topic_id INTEGER PRIMARY KEY, tokens TEXT)"
            )
            cache.executemany(
                "INSERT INTO title_tokens VALUES (?, ?)",
                [
                    (1, json.dumps(["候选", "AI"])),
                    (2, json.dumps(["候选", "AI"])),
                    (3, json.dumps(["候选", "Python"])),
                    (4, json.dumps(["AI"])),
                ],
            )
            cache.commit()
            cache.close()

            coverage = {}
            rows = collect_candidates(
                source_path,
                cache_path,
                {"AI", "Python"},
                {"候选"},
                "2026-07",
                min_count=3,
                min_authors=3,
                min_nodes=3,
                limit=10,
                coverage=coverage,
            )

        self.assertEqual(len(rows), 1)
        candidate = rows[0]
        self.assertEqual(candidate["term"], "候选")
        self.assertEqual(candidate["recent_12m"], 2)
        self.assertEqual(candidate["previous_12m"], 1)
        self.assertEqual(candidate["active_periods"], 3)
        self.assertEqual(candidate["peak_period"], "2026-07")
        self.assertEqual(candidate["peak_count"], 1)
        self.assertEqual(candidate["top_author_share"], 0.3333)
        self.assertEqual(candidate["top_node_share"], 0.3333)
        self.assertEqual(candidate["closest_indexed_term"], "AI")
        self.assertEqual(candidate["closest_indexed_overlap"], 0.6667)
        self.assertEqual(candidate["recent_share_per_10k"], 6666.667)
        self.assertEqual(candidate["previous_share_per_10k"], 10000.0)
        self.assertTrue(candidate["configured"])
        self.assertEqual(coverage["eligible_titles"], 4)
        self.assertEqual(coverage["covered_titles"], 4)
        self.assertEqual(coverage["coverage_rate"], 1.0)
        self.assertEqual(coverage["average_indexed_terms_per_title"], 1.0)


if __name__ == "__main__":
    unittest.main()
