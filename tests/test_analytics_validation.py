import unittest

from scripts.validate_analytics import validate_annual_keyword_rows, validate_period_post_ranking


class AnalyticsValidationTest(unittest.TestCase):
    def test_preview_only_january_has_no_annual_keyword_rows(self):
        completed = {"2025"}
        validate_annual_keyword_rows("2026", [], completed)
        validate_annual_keyword_rows("2025", [["2025"] + [0] * 11], completed)
        with self.assertRaises(ValueError):
            validate_annual_keyword_rows("2026", [["2026"] + [0] * 11], completed)
        with self.assertRaises(ValueError):
            validate_annual_keyword_rows("2025", [], completed)

    def test_period_engagement_lists_can_be_empty_but_must_observe_the_floor(self):
        for metric in ("favorite_count", "thank_count"):
            with self.subTest(metric=metric):
                posts = {1: {metric: 5}, 2: {metric: 4}}
                validate_period_post_ranking(metric, [], posts, "2026-01")
                validate_period_post_ranking(metric, [1], posts, "2026")
                with self.assertRaisesRegex(ValueError, "below-threshold"):
                    validate_period_post_ranking(metric, [2], posts, "2026-01")
                with self.assertRaisesRegex(ValueError, "missing ranked post"):
                    validate_period_post_ranking(metric, [3], posts, "2026")
