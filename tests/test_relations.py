import unittest
from pathlib import Path

from analysis.builders.relations import RelationHistory, ranked_relations


class RelationsTest(unittest.TestCase):
    def test_sparse_counts_keep_months_and_omit_single_post_users(self):
        history = RelationHistory("tag")
        history.add("AI", "2026-02", {"工具"}, {"代码"}, "create", "abc")
        history.add("AI", "2026-01", {"工具"}, {"代码", "test"}, "qna", "abc")
        history.add("AI", "2026-01", set(), set(), "qna", "xyz")
        files = {}
        name = history.export("AI", {"代码"}, {"abc": 2, "xyz": 1}, Path("."), files.__setitem__)
        data = files[Path(name)]
        self.assertEqual(ranked_relations(data, {"2026-01"}, 1), [("代码", 1)])
        self.assertEqual(ranked_relations(data, {"2026-01"}, 2), [("qna", 2)])
        self.assertEqual(ranked_relations(data, {"2026-01", "2026-02"}, 1), [("代码", 2)])
        self.assertEqual(data["labels"], [["工具"], ["代码"], ["qna", "create"], ["abc"]])
        self.assertEqual(data["rows"], [
            ["2026-01", [0, 1], [0, 1], [0, 2], [0, 1]],
            ["2026-02", [0, 1], [0, 1], [1, 1], [0, 1]],
        ])
