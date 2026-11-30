from __future__ import annotations

import sqlite3
from collections import defaultdict

from v2ex_scrapy.analysis_policy import EXCLUDED_THANK_USERS, REPRESENTATIVE_COMMENT_MIN_THANKS
from v2ex_scrapy.change_tracking import MIN_TRACKED_CREATE_AT

from .common import comment_text, month_for, period_end_timestamp
from .rankings import push_top


def build_period_comment_heaps(
    source: sqlite3.Connection,
    preview_end_period: str,
    complete_end_period: str,
) -> tuple[dict[str, list], dict[str, list]]:
    monthly: dict[str, list] = defaultdict(list)
    annual: dict[str, list] = defaultdict(list)
    placeholders = ",".join("?" for _ in EXCLUDED_THANK_USERS)
    for row in source.execute(
        f"""
        SELECT c.id, c.topic_id, c.commenter, c.thank_count, c.no, t.title,
               c.content, c.create_at
        FROM comment c
        JOIN topic t ON t.id = c.topic_id
        WHERE c.create_at >= ? AND c.create_at < ? AND c.thank_count >= ? AND t.clicks >= 0
          AND LOWER(c.commenter) NOT IN ({placeholders})
        """,
        (MIN_TRACKED_CREATE_AT, period_end_timestamp(preview_end_period),
         REPRESENTATIVE_COMMENT_MIN_THANKS, *EXCLUDED_THANK_USERS),
    ):
        period = month_for(row[7])
        comment = {
            "id": row[0], "topic_id": row[1], "commenter": row[2],
            "thank_count": row[3], "no": row[4], "topic_title": row[5],
            "content": None, "create_at": row[7], "_raw": row[6],
        }
        item = (row[3], row[0], comment)
        push_top(monthly[period], item)
        if period <= complete_end_period:
            push_top(annual[period[:4]], item)

    # Shared winners use the same dictionary in both heaps.
    for groups in (monthly, annual):
        for heap in groups.values():
            for _, _, comment in heap:
                if "_raw" in comment:
                    comment["content"] = comment_text(comment.pop("_raw"))
    return monthly, annual
