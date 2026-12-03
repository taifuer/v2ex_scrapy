import unittest

from analysis.builders.observation_text import change_text, discussion_title


class ObservationTextTest(unittest.TestCase):
    def test_change_wording_handles_both_directions_and_zero_baselines(self):
        self.assertEqual(change_text(120, 100), "增加 20.0%")
        self.assertEqual(change_text(80, 100), "减少 20.0%")
        self.assertEqual(change_text(100, 100), "基本持平")
        self.assertEqual(change_text(0, 0), "仍为零")
        self.assertEqual(change_text(10, 0), "从零增至 10")

    def test_title_tracks_both_directions_and_falls_back_when_they_move_together(self):
        self.assertEqual(discussion_title(80, 100, 20, 10), "帖子减少，同期评论与发帖之比提高")
        self.assertEqual(discussion_title(120, 100, 10, 20), "帖子增加，同期评论与发帖之比降低")
        self.assertEqual(discussion_title(120, 100, 20, 10), "前后五年的帖子与评论规模")
