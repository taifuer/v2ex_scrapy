import tempfile
import unittest
from pathlib import Path

from v2ex_scrapy.DB import DB
from v2ex_scrapy.items import CommentItem, MemberItem, TopicItem, TopicSupplementItem
from v2ex_scrapy.pipelines import TutorialScrapyPipeline


class PipelineTest(unittest.TestCase):
    def test_unknown_names_are_independent_uid_placeholders(self):
        pipeline = TutorialScrapyPipeline.__new__(TutorialScrapyPipeline)
        pipeline.db = DB(":memory:")
        self.addCleanup(pipeline.db.close)
        def member(uid, name=""):
            return MemberItem(uid=uid, username=name, create_at=0, avatar_url="", social_link=[])
        pipeline.process_members([member(10), member(11), member(12), member(10)])
        self.assertEqual(pipeline.db.session.query(MemberItem).count(), 3)
        pipeline.process_members([member(11, "bob"), member(11)])
        self.assertEqual({(m.uid, m.username) for m in pipeline.db.session.query(MemberItem)},
                         {(10, ""), (11, "bob"), (12, "")})

    def test_member_refresh_merges_duplicate_placeholder_into_valid_profile(self):
        pipeline = TutorialScrapyPipeline.__new__(TutorialScrapyPipeline)
        pipeline.db = DB(":memory:")
        self.addCleanup(pipeline.db.close)
        pipeline.db.session.add_all([
            MemberItem(username="alice", uid=-1, create_at=0, avatar_url="", social_link=[]),
            MemberItem(username="alice", uid=42, create_at=100, avatar_url="old.png", social_link=[]),
        ])
        pipeline.db.session.commit()
        pipeline.process_members([
            MemberItem(username="alice", uid=42, create_at=101, avatar_url="new.png", social_link=[]),
        ])
        saved = pipeline.db.session.query(MemberItem).one()
        self.assertEqual((saved.uid, saved.create_at, saved.avatar_url), (42, 101, "new.png"))

    def test_member_success_repairs_placeholder_and_failure_never_erases_profile(self):
        pipeline = TutorialScrapyPipeline.__new__(TutorialScrapyPipeline)
        pipeline.db = DB(":memory:")
        def member(uid, created, avatar):
            return MemberItem(username="alice", uid=uid, create_at=created, avatar_url=avatar, social_link=[])
        pipeline.process_members([member(-1, 0, "")])
        self.assertTrue(pipeline.db.member_needs_refresh("alice"))
        pipeline.process_members([member(42, 100, "avatar.png")])
        pipeline.process_members([member(-1, 0, "")])
        saved = pipeline.db.session.query(MemberItem).one()
        self.assertEqual((saved.uid, saved.create_at, saved.avatar_url), (42, 100, "avatar.png"))
        self.assertFalse(pipeline.db.member_needs_refresh("alice"))
        pipeline.process_members([member(42, 101, "new.png")])
        self.assertEqual(saved.avatar_url, "new.png")
        pipeline.db.close()

    def test_supplement_refetch_replaces_unknown_time_without_losing_distinct_updates(self):
        with tempfile.TemporaryDirectory() as directory:
            pipeline = TutorialScrapyPipeline.__new__(TutorialScrapyPipeline)
            pipeline.db = DB(str(Path(directory) / "test.sqlite"))
            def supplement(content, timestamp):
                return TopicSupplementItem(topic_id=10, content=content, create_at=timestamp)
            pipeline.process_it([supplement("same", 0), supplement("different", 0)])
            pipeline.process_it([supplement("same", 100), supplement("same", 100)])
            pipeline.process_it([supplement("same", 0), supplement("same", 200)])
            saved = pipeline.db.session.query(TopicSupplementItem).all()
            self.assertEqual(
                {(item.content, item.create_at) for item in saved},
                {("same", 100), ("same", 200), ("different", 0)},
            )
            pipeline.db.close()

    def test_topic_refresh_preserves_known_interactions_when_page_hides_them(self):
        with tempfile.TemporaryDirectory() as directory:
            pipeline = TutorialScrapyPipeline.__new__(TutorialScrapyPipeline)
            pipeline.db = DB(str(Path(directory) / "test.sqlite"))
            original = TopicItem(
                id_=10,
                author="alice",
                title="Original",
                content="content",
                node="python",
                tag=["Python"],
                clicks=100,
                votes=2,
                create_at=100,
                thank_count=4,
                favorite_count=8,
                reply_count=3,
            )
            refreshed = TopicItem(
                id_=10,
                author="alice",
                title="Refreshed",
                content="content",
                node="python",
                tag=["Python"],
                clicks=120,
                votes=3,
                create_at=100,
                thank_count=-1,
                favorite_count=-1,
                reply_count=5,
            )

            pipeline.process_topics([original])
            pipeline.process_topics([refreshed])
            saved = pipeline.db.session.get(TopicItem, 10)

            self.assertEqual(saved.clicks, 120)
            self.assertEqual(saved.reply_count, 5)
            self.assertEqual(saved.thank_count, 4)
            self.assertEqual(saved.favorite_count, 8)
            pipeline.db.close()

    def test_comment_refresh_updates_existing_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            pipeline = TutorialScrapyPipeline.__new__(TutorialScrapyPipeline)
            pipeline.db = DB(str(Path(directory) / "test.sqlite"))
            original = CommentItem(
                id_=1,
                topic_id=10,
                commenter="alice",
                content="old",
                thank_count=1,
                create_at=100,
                no=1,
            )
            refreshed = CommentItem(
                id_=1,
                topic_id=10,
                commenter="alice",
                content="new",
                thank_count=3,
                create_at=100,
                no=1,
            )

            pipeline.process_comments([original])
            pipeline.process_comments([refreshed])
            saved = pipeline.db.session.get(CommentItem, 1)

            self.assertEqual(saved.content, "new")
            self.assertEqual(saved.thank_count, 3)
            pipeline.db.close()


if __name__ == "__main__":
    unittest.main()
