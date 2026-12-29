"""Build the presentation from existing aggregates and a few primary-key lookups."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median
from analysis.publication import connect_public_source

from .common import LOCAL_TIMEZONE, comment_prose_text, comment_text, month_for
from .rankings import percent_change
from .relations import ranked_relations
from .topics import matches_topic_group, matching_group_topics


_RANKING_LIMIT = 5


# Excerpts are emitted only when the locally stored body still contains them.
_POST_CASES = {
    1233409: (
        "额度与重置", "作者已把编码工具用于工作，额度何时恢复成为实际安排的一部分。",
        "这种随机导致工作量根本无法提前安排",
    ),
    1230673: ("Codex 额度", "", "我要把 codex 订阅到天荒地老"),
    1256017: ("Claude 账号", "", "九月份开始 vibe coding 做自己的量化模型"),
    1228376: ("Kimi 使用体验", "", "这几天被 Kimi K3 刷屏了"),
    1234521: ("DeepSeek 接入", "", "这样填即可"),
    1256081: ("Claude 选型", "", "如题，大模型千千万"),
    1145431: ("用量与成本", "", "我看了下 cursor 后台调用"),
    1205752: ("自动开发", "", "我日常用 Claude Code 做项目开发"),
    1127383: ("买入后第一天", "", "800 出头的价格买入的"),
    1127580: ("次日更新", "", "怎么我一上车买黄金就崩盘了"),
    1189172: ("九个月后", "", "不知道 30 万买黄金现在价值多少了"),
    1052339: (
        "家庭与稳定性", "被裁后的岗位选择，也牵涉家庭团聚。",
        "但至少让孩子可以不当留守儿童",
    ),
    1117738: (
        "寻找博主", "寻找可以参考的投资博主。",
        "还是专业的事交给专业的人, 抄作业得了",
    ),
    985269: (
        "月供变化", "利率调整被记录为每月少付 1000 元。",
        "25 号转完浮动调成 4.2 ，月省 1000",
    ),
    1030463: (
        "办事记录", "把一次开户经历写成流程与注意事项，留下可供查阅的经验。",
        "开了 6 张卡，一天内开了 5 张",
    ),
    1031215: (
        "租房指南", "从宽带到暴雨等居住细节，一份指南记录了租房时容易遗漏的问题。",
        "我想在深圳租到一个能痛快上网的房子。",
    ),
}

_POST_EVIDENCE = {
    1145431: ("要是能本地部署 claude 就好了。",),
    1205752: ("我把描述复制出来贴给 Claude Code ，等它做完，再把总结贴回 Asana 。",),
    1233409: (
        "与其这样，宁可不要这种随机派糖，换周额度增加多一点点。",
    ),
    1030463: (
        "我每家分行都提前在 Google 地图上标记收藏了地点，预估了银行之间的线路，"
        "在 Notes 上记录了分行名称、地址、预约时间，提前做好了规划。",
    ),
    1031215: (
        "找公寓管理人员和本地的宽带装维人员确认能否自己拉宽带，以及实地看有没有光纤盒。",
        "对于房门是否隔音，我推荐放音频实测：1.iOS 默认闹钟「雷达」 2.人声。",
    ),
}

_COMMENT_CASES = {
    3972029: (335687, "什么?v2 还有不用 Mac 的人?"),
    3972054: (335687, "平时用 linux ，偶尔才会切到 Windows 打把游戏放松下"),
    5432223: (437760, "我相信大多数 v 友遇到这种情况都会和我一样的做法"),
    15806661: (1105715, "刷五六分钟之后就开始干活，然后干活间隙再逛逛"),
}

_KEYWORD_STAGES = (
    ("2014-01", "2014-12", "移动开发与招聘", ("iOS", "Android", "工程师", "招聘")),
    ("2020-01", "2021-12", "疫情、硬件与远程", ("疫情", "M1", "MacBook", "远程")),
    ("2022-01", "2023-12", "生成式 AI 的产品与接口", ("ChatGPT", "OpenAI", "API", "模型")),
    ("2025-01", "2025-12", "模型与编码工具", ("DeepSeek", "Cursor", "Claude Code", "Agent")),
    ("2026-01", None, "编码工具与使用限制", ("Codex", "Agent", "Claude Code", "额度")),
)


def _ratio(count: float, denominator: float, scale: int = 1, digits: int = 1) -> float:
    return round(count / denominator * scale, digits) if denominator else 0.0


def _known(value) -> int | None:
    return int(value) if value is not None and int(value) >= 0 else None


def _window(periods: list[str]) -> str:
    return f"{periods[0]} 至 {periods[-1]}" if periods else "无完整月份"


def _counts(rows: list[list], periods: set[str]) -> dict:
    result = defaultdict(int)
    for period, name, count, *_ in rows:
        if period in periods:
            result[period, name] += int(count)
    return result


def _annual(counts: dict) -> dict:
    result = defaultdict(int)
    for (period, name), count in counts.items():
        result[period[:4], name] += count
    return result


def _chart(
    kind: str,
    categories: list[str],
    series: list[dict],
    axis_name: str,
    unit: str,
    *,
    partial=(),
    annotations=(),
    **extra,
) -> dict:
    if any(len(item["values"]) != len(categories) for item in series):
        raise ValueError("presentation series must match categories")
    return {
        "kind": kind, "categories": categories, "series": series,
        "axis_name": axis_name, "unit": unit,
        "partial": [category for category in partial if category in categories],
        "annotations": [item for item in annotations if item["category"] in categories],
        **extra,
    }


def _read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def _matching_scale(scale: dict, overview: dict, periods: list[str]) -> bool:
    metadata = scale.get("metadata", {})
    source_metadata = overview["metadata"]
    month_numbers = [int(period[:4]) * 12 + int(period[5:]) for period in periods]
    # A full-history aggregate cannot be relabelled across missing/incomplete months.
    if (metadata.get("scope") != "complete_history"
            or metadata.get("start_period") != source_metadata["start_period"]
            or metadata.get("end_period") != source_metadata["default_end_period"]
            or periods[0] != metadata.get("start_period")
            or periods[-1] != metadata.get("end_period")
            or month_numbers != list(range(month_numbers[0], month_numbers[-1] + 1))):
        return False
    counts = metadata.get("counts", {})
    included = set(periods)
    return all(
        counts.get(name) == sum(row[key] for row in overview["periods"] if row["period"] in included)
        for name, key in (("posts", "topic_count"), ("comments", "comment_count"))
    )


def _scale_rows(metric: dict, thresholds: tuple[int, ...], maximum_observed: int) -> list[dict]:
    observed = metric.get("observed_count")
    if type(observed) is not int or not 0 < observed <= maximum_observed:
        return []
    rows = {row["threshold"]: row for row in metric.get("rows", [])}
    selected = [rows.get(threshold, {}) for threshold in thresholds]
    counts = [row.get("count") for row in selected]
    if any(type(count) is not int or not 0 <= count <= observed for count in counts):
        return []
    if counts != sorted(counts, reverse=True):
        return []
    return selected


def _keyword_context(public_dir: Path, counts: dict, names: tuple[str, ...]) -> dict:
    index = _read_json(public_dir / "dynamic-content-hotspots-index.json")
    buckets, result = {}, {}
    for name in names:
        bucket = index.get("terms", {}).get(name, {}).get("bucket")
        if not bucket:
            continue
        if bucket not in buckets:
            buckets[bucket] = _read_json(public_dir / f"dynamic-content-term-details-{bucket}.json")
        detail = buckets[bucket].get("details", {}).get(name, {})
        expected = {period: value for (period, term), value in counts.items() if term == name and value}
        actual = {row[0]: row[2] for row in detail.get("rows", []) if row[2]}
        total = sum(expected.values())
        if not total or sum(actual.values()) != detail.get("total"):
            continue
        if actual == expected:
            nodes = dict(detail.get("nodes", []))
            related = detail.get("related_terms", [])
        else:
            # The deck ends at the last complete month. Never use an all-time
            # ranking for that window if the live dashboard includes newer posts.
            if not detail.get("relations") or any(actual.get(p) != n for p, n in expected.items()):
                continue
            history = _read_json(public_dir / detail["relations"])
            if not history:
                continue
            nodes = dict(ranked_relations(history, set(expected), 2))
            if sum(nodes.values()) != total:
                continue
            related = ranked_relations(history, set(expected), 1)[:20]
        if any(type(value) is not int or not 0 <= value <= total for value in nodes.values()):
            continue
        if sum(nodes.values()) > total:
            continue
        monthly = {}
        # A sparse series is usable only when it reconciles to the full pair count.
        for other, values in detail.get("related_months", {}).items():
            if actual != expected and isinstance(values, dict):
                values = {p: value for p, value in values.items() if p in expected}
            if (isinstance(values, dict) and values
                    and all(type(n) is int and 0 < n <= min(expected.get(p, 0), counts.get((p, other), 0))
                            for p, n in values.items())
                    and sum(values.values()) == dict(related).get(other)):
                monthly[other] = values
        result[name] = {"total": total, "nodes": nodes, "related": related, "monthly": monthly}
    return result


def _ai_pairs(context: dict, charts: dict, recent: list[str], label: str, totals: dict) -> dict:
    # Start from the two words, not the product names: each list uses its own title count.
    pairs = (("重置", "Codex", "reset_terms"), ("封号", "Claude", "ban_terms"))
    panels, summaries, rankings = [], [], {}
    timing, reverse = [], []
    for word, product, key in pairs:
        detail = context.get(word)
        if not detail or len(detail["related"]) < 5:
            return {}
        top = detail["related"][:5]
        names, values = zip(*top)
        if (len(set(names)) != 5 or word in names or product not in names
                or any(type(n) is not int or not 0 < n <= detail["total"] for n in values)
                or list(values) != sorted(values, reverse=True)):
            return {}
        hits = dict(top)[product]
        monthly = detail["monthly"].get(product)
        if monthly:
            recent_hits = sum(monthly.get(p, 0) for p in recent)
            when = "同期" if timing else f" {label}"
            subject = f"同时提到 {product} 和“{word}”的 {hits:,} 篇帖子"
            if recent_hits == hits:
                timing.append(f"{subject}均发表于{when}。")
            else:
                timing.append(f"{subject}中，{recent_hits:,} 篇发表于{when}。")
        if totals[product] >= hits:
            reverse.append(f"提到 {product} 的标题中，{hits / totals[product]:.1%} 包含“{word}”")
        panels.append({"chart": key, "title": f"含“{word}”的 {detail['total']:,} 个标题",
                       "detail": f"{hits / detail['total']:.1%} 也提到 {product}"})
        if names[0] == product and values[0] > values[1]:
            summaries.append(f"在含“{word}”的标题中，{product} 出现的次数是“{names[1]}”的 {hits / values[1]:.1f} 倍。")
        else:
            summaries.append(f"有 {hits:,} 个标题同时提到“{word}”和 {product}。")
        rankings[key] = _chart("horizontal_bar", list(names), [{"name": word, "values": list(values)}],
                               "同时提及的帖子数", "帖", category_kind="keyword")
    peak = max(chart["series"][0]["values"][0] for chart in rankings.values())
    for chart in rankings.values():
        chart["axis_max"] = ((peak + 49) // 50) * 50
    charts.update(rankings)
    return {
        "panels": panels,
        "summary": "".join(timing if len(timing) == len(pairs) else summaries),
        "reverse": "；".join(reverse) + "。" if len(reverse) == len(pairs) else "",
    }


def _source_rows(source_db, query: str, params: list[int]) -> list[dict]:
    if source_db is None:
        return []
    owns_connection = not isinstance(source_db, sqlite3.Connection)
    if owns_connection:
        path = Path(source_db)
        if not path.is_file():
            return []
        source = connect_public_source(path)
    else:
        source = source_db
    try:
        cursor = source.execute(query, params)
        columns = [column[0] for column in cursor.description]
        return [dict(zip(columns, row)) for row in cursor]
    except sqlite3.OperationalError as error:
        if str(error).startswith("no such table:"):
            return []
        raise
    finally:
        if owns_connection:
            source.close()


def _load_posts(source_db, periods: set[str], groups: dict) -> dict[int, dict]:
    if not periods:
        return {}
    ids = sorted(_POST_CASES)
    rows = _source_rows(
        source_db,
        f"""SELECT id, title, node, tag, content, create_at, clicks,
                   favorite_count, thank_count, reply_count
            FROM topic WHERE id IN ({','.join('?' for _ in ids)})""",
        ids,
    )
    posts = {}
    for row in rows:
        timestamp = row["create_at"]
        if not timestamp or month_for(timestamp) not in periods or not row["title"]:
            continue
        topic_id = row["id"]
        badge, note, excerpt = _POST_CASES[topic_id]
        text = comment_text(row["content"])
        prose = " ".join(comment_prose_text(text).split())
        verified = excerpt in prose
        if not verified:
            note = ""
        if topic_id == 1117738:
            tags = set(json.loads(row["tag"] or "[]"))
            group = groups.get("finance", {})
            if not matches_topic_group(row["node"], tags, group):
                continue
            matched = sorted(matching_group_topics(tags, group))
            basis = "原始话题 " + matched[0] if matched else f"节点 {row['node']}"
            note = f"{note}（{basis}）" if note else basis
        post = {
            "id": topic_id, "title": row["title"], "node": row["node"],
            "date": datetime.fromtimestamp(timestamp, LOCAL_TIMEZONE).strftime("%Y-%m-%d"),
            "clicks": _known(row["clicks"]), "favorites": _known(row["favorite_count"]),
            "thanks": _known(row["thank_count"]), "replies": _known(row["reply_count"]),
            "url": f"https://www.v2ex.com/t/{topic_id}", "badge": badge,
            "selection": "人工选取", "note": note,
        }
        if verified:
            post["excerpt"] = excerpt
            evidence = []
            remaining = 100 - len(excerpt)
            for paragraph in _POST_EVIDENCE.get(topic_id, ()):
                # Keep contiguous text, including line breaks; never stitch or truncate quotes.
                if (not paragraph or paragraph not in text or len(paragraph) > remaining
                        or any(paragraph in prior or prior in paragraph for prior in [excerpt, *evidence])):
                    continue
                evidence.append(paragraph)
                remaining -= len(paragraph)
                if len(evidence) == 2:
                    break
            if evidence:
                post["evidence"] = evidence
        posts[topic_id] = post
    return posts


def _ranking_posts(rows, metric):
    label = "收藏" if metric == "favorite_count" else "感谢"
    result = []
    for row in rows[:_RANKING_LIMIT]:
        date = datetime.fromtimestamp(row["create_at"], LOCAL_TIMEZONE).strftime("%Y-%m-%d") if row.get("create_at") else row.get("period", "")
        post = {
            "id": row["id"], "title": row.get("title", f"帖子 #{row['id']}"),
            "node": row.get("node", ""), "date": date,
            "clicks": _known(row.get("clicks")), "favorites": _known(row.get("favorite_count")),
            "thanks": _known(row.get("thank_count")), "replies": _known(row.get("reply_count")),
            "url": f"https://www.v2ex.com/t/{row['id']}",
            "badge": f"{label}第 {len(result) + 1} 名", "selection": f"{label} Top {_RANKING_LIMIT}",
            "rank": len(result) + 1, "ranking_metric": "favorites" if metric == "favorite_count" else "thanks",
        }
        post[post["ranking_metric"]] = _known(row.get(metric, row.get("value")))
        result.append(post)
    return result


def _ranked_comments(rows, periods, limit):
    candidates = []
    seen = set()
    for row in sorted(rows, key=lambda item: (-(item.get("thank_count") or 0), -item["id"])):
        if (row["id"] in seen or str(row.get("commenter", "")).casefold() == "usdc"
                or _record_period(row) not in periods or (row.get("thank_count") or 0) <= 0):
            continue
        seen.add(row["id"])
        candidates.append(row)
        if len(candidates) == limit:
            break
    return candidates


def _ranking_comments(ranked):
    result = []
    for row in ranked[:_RANKING_LIMIT]:
        text = comment_prose_text(row.get("content"))
        result.append({
            "id": row["id"], "topic_id": row["topic_id"], "username": row.get("commenter", ""),
            "date": datetime.fromtimestamp(row["create_at"], LOCAL_TIMEZONE).strftime("%Y-%m-%d") if row.get("create_at") else row.get("period", ""),
            "text": text[:500] + ("…" if len(text) > 500 else "") if text else "评论仅含媒体或原文未收录，请查看原帖。",
            "thanks": row["thank_count"], "topic_title": row.get("topic_title", ""),
            "url": f"https://www.v2ex.com/t/{row['topic_id']}#r_{row['id']}",
            "label": f"感谢第 {len(result) + 1} 名",
        })
    return result


def _load_comments(source_db, periods: set[str]) -> dict[int, dict]:
    ids = sorted(_COMMENT_CASES)
    rows = _source_rows(
        source_db,
        f"""SELECT c.id, c.topic_id, c.commenter, c.content, c.create_at,
                   c.thank_count, t.create_at AS topic_created_at
            FROM comment AS c JOIN topic AS t ON t.id = c.topic_id
            WHERE c.id IN ({','.join('?' for _ in ids)})""",
        ids,
    )
    comments = {}
    for row in rows:
        topic_id, excerpt = _COMMENT_CASES[row["id"]]
        if (row["topic_id"] != topic_id
                or any(not row[key] or month_for(row[key]) not in periods
                       for key in ("create_at", "topic_created_at"))):
            continue
        prose = " ".join(comment_prose_text(comment_text(row["content"])).split())
        if excerpt not in prose:
            continue
        comments[row["id"]] = {
            "id": row["id"], "topic_id": topic_id, "username": row["commenter"],
            "date": datetime.fromtimestamp(row["create_at"], LOCAL_TIMEZONE).strftime("%Y-%m-%d"),
            "text": excerpt, "thanks": _known(row["thank_count"]),
            "url": f"https://www.v2ex.com/t/{topic_id}#r_{row['id']}",
        }
    # The joke is only useful with its independently verified counterexample.
    if 3972029 in comments and 3972054 in comments:
        comments[3972029].update(
            label="调侃", note="同帖第 8 楼则提到自己使用 Linux。",
        )
    else:
        comments.pop(3972029, None)
    if 15806661 in comments:
        comments[15806661].update(
            label="个人自述", note="这位成员会在开工前和工作间隙逛站。",
        )
    if 5432223 in comments:
        comments[5432223].update(
            label="互助回应", note="主动退回转错的款项后，收款人回应大家的感谢。",
        )
    return comments


def _record_period(record: dict) -> str:
    if record.get("create_at"):
        return month_for(record["create_at"])
    return record.get("period", record.get("date", "")[:7])


def build_presentation(
    overview: dict,
    topics: dict,
    nodes: dict,
    lifecycle: dict,
    engagement: dict,
    content_rows: list[list],
    source_db: Path | str | sqlite3.Connection | None,
    public_dir: Path | str,
    scale: dict | None = None,
) -> dict:
    metadata = overview["metadata"]
    end = metadata["default_end_period"]
    start = metadata["start_period"]
    incomplete = set(metadata.get("incomplete_periods", []))
    complete = sorted(
        (row for row in overview["periods"]
         if start <= row["period"] <= end and row["period"] not in incomplete),
        key=lambda row: row["period"],
    )
    periods = [row["period"] for row in complete]
    if not periods:
        raise ValueError("presentation requires at least one complete month")
    period_set = set(periods)
    analysis_periods = periods[-120:]
    analysis_period_set = set(analysis_periods)
    previous_periods, current_periods = periods[-120:-60], periods[-60:]
    overview_by_period = {row["period"]: row for row in complete}

    def total(selected, key):
        return sum(int(overview_by_period[period][key]) for period in selected)

    def average(selected, key):
        return total(selected, key) / len(selected) if selected else 0.0

    tag_counts = _counts(topics.get("rows", []), period_set)
    group_counts = _counts(topics.get("group_rows", []), period_set)
    node_counts = _counts(nodes.get("rows", []), period_set)
    content_counts = _counts(content_rows, period_set)
    annual_tags, annual_groups = _annual(tag_counts), _annual(group_counts)
    annual_nodes, annual_content = _annual(node_counts), _annual(content_counts)
    year_periods = defaultdict(list)
    for period in periods:
        year_periods[period[:4]].append(period)
    years = sorted(year_periods)
    year_topics = {year: total(year_periods[year], "topic_count") for year in years}
    partial = [year for year in years if len(year_periods[year]) < 12]

    def year_label(year):
        months = year_periods.get(year, [])
        if not months:
            return f"{year} 年未覆盖"
        if year not in partial:
            return f"{year} 全年"
        first, last = int(months[0][5:]), int(months[-1][5:])
        if len(months) == last - first + 1:
            return f"{year} 年 {first}-{last} 月"
        return f"{year} 年 {len(months)} 个完整月份"

    year_annotations = [{"category": year, "label": year_label(year)} for year in partial]
    annual_note = f"{_window(periods)}。"
    if years[-1] in partial:
        annual_note += year_label(years[-1]) + "。"
    full_note = f"{_window(periods)}，{len(periods)} 个完整月份。"
    group_definitions = {group["name"]: group for group in topics.get("groups", [])}
    group_labels = {name: group["label"] for name, group in group_definitions.items()}

    def count(counter, name, selected):
        return sum(counter.get((period, name), 0) for period in selected)

    def annual_series(counter, names, scale=10_000, labels=None):
        return [
            {"name": (labels or {}).get(name, name), "values": [
                _ratio(counter.get((year, name), 0), year_topics[year], scale,
                       2 if scale == 100 else 1) for year in years
            ]} for name in names
        ]

    def monthly_series(counter, names, selected):
        return [
            {"name": name, "values": [counter.get((period, name), 0) for period in selected]}
            for name in names
        ]

    def peak(counter, name):
        value, period = max((counter.get((period, name), 0), period) for period in periods)
        return {"period": period, "count": value}

    def annual_rate_peak(counter, name):
        return max(years, key=lambda year: (
            counter.get((year, name), 0) / year_topics[year] if year_topics[year] else 0
        ))

    def recent_peak_share(name):
        windows = [periods[index - 11:index + 1] for index in range(11, len(periods))]
        maximum = max((count(tag_counts, name, window) for window in windows), default=0)
        return _ratio(count(tag_counts, name, periods[-12:]), maximum, 100)

    current_topics = total(current_periods, "topic_count")
    previous_topics = total(previous_periods, "topic_count")
    current_comments = total(current_periods, "comment_count")
    previous_comments = total(previous_periods, "comment_count")
    all_topics, all_comments = total(periods, "topic_count"), total(periods, "comment_count")
    scale_data = _read_json(Path(public_dir) / "dynamic-scale-distribution.json") if scale is None else scale
    if not _matching_scale(scale_data, overview, periods):
        scale_data = {}
    commenter_metric = scale_data.get("member_metrics", {}).get("comments", {})
    invitation_period = "2024-05"
    before = [period for period in periods if "2023-05" <= period < invitation_period]
    after = [period for period in periods if invitation_period <= period <= "2025-04"]
    window_size = min(len(before), len(after))
    before, after = (before[-window_size:], after[:window_size]) if window_size else ([], [])
    members_before, members_after = average(before, "member_count"), average(after, "member_count")
    community = {
        "topic_change": round(percent_change(current_topics, previous_topics), 1),
        "comment_change": round(percent_change(current_comments, previous_comments), 1),
        "previous_avg_replies": _ratio(total(previous_periods, "reply_count"), previous_topics),
        "current_avg_replies": _ratio(total(current_periods, "reply_count"), current_topics),
        "invitation_period": invitation_period,
        "members_before": round(members_before), "members_after": round(members_after),
        "member_change": round(percent_change(members_after, members_before), 1),
        "topics_after_change": round(percent_change(
            average(after, "topic_count"), average(before, "topic_count")
        ), 1),
        "comments_after_change": round(percent_change(
            average(after, "comment_count"), average(before, "comment_count")
        ), 1),
    }
    comparison_groups = ("apple", "engineering", "ai", "home", "career", "creation")
    topic_shifts = {
        "previous_start": previous_periods[0] if previous_periods else "",
        "previous_end": previous_periods[-1] if previous_periods else "",
        "current_start": current_periods[0], "current_end": current_periods[-1],
        **{f"{name}_change": round(percent_change(
            count(group_counts, name, current_periods), count(group_counts, name, previous_periods)
        ), 1) for name in ("engineering", "career", "ai", "creation", "home")},
        "apple_share": _ratio(
            count(group_counts, "apple", analysis_periods),
            total(analysis_periods, "topic_count"), 100, 2,
        ),
        "subscription": {name: {
            "previous": count(tag_counts, name, previous_periods),
            "current": count(tag_counts, name, current_periods),
        } for name in ("拼车", "88vip", "订阅")},
    }
    node_totals = defaultdict(int)
    for (_, node), value in node_counts.items():
        node_totals[node] += value
    top_nodes = [
        {"node": node, "topics": value, "share": _ratio(value, all_topics, 100, 2)}
        for node, value in sorted(node_totals.items(), key=lambda item: (-item[1], item[0]))[:10]
    ]

    def ranked_posts(metric):
        eligible = {post["id"]: post for post in engagement.get("top_posts", {}).get(metric, [])
                    if _record_period(post) in period_set
                    and (_known(post.get(metric, post.get("value"))) or 0) > 0}
        return sorted(eligible.values(), key=lambda post: (-post.get(metric, post.get("value")), -post["id"]))[:20]

    favorites, thanked = ranked_posts("favorite_count"), ranked_posts("thank_count")
    overlap = len({post["id"] for post in favorites} & {post["id"] for post in thanked})
    complete_rankings = len({post["id"] for post in favorites}) == len({post["id"] for post in thanked}) == 20
    overlap_value = f"{overlap} / 20" if complete_rankings else "未提供"
    comments = _ranked_comments(engagement.get("top_comments", []), period_set, 100)
    lengths = [len(text) for row in comments if (text := comment_prose_text(row.get("content")))]

    def ranking_leader(posts):
        if not posts:
            return {}
        return {"id": posts[0]["id"], "title": posts[0].get("title", ""),
                "value": _known(posts[0].get("value"))}

    interaction = {
        "ranking_size": 20, "overlap": overlap,
        "favorite_post": ranking_leader(favorites), "thanked_post": ranking_leader(thanked),
        "comment_median_length": median(lengths) if lengths else 0,
        "short_comments": sum(length <= 30 for length in lengths),
        "comment_sample_size": len(lengths),
        "comment_top_thanks": _known(comments[0].get("thank_count")) if comments else None,
        "favorite_programmer_count": sum(post.get("node") == "programmer" for post in favorites),
        "thanked_life_count": sum(post.get("node") == "life" for post in thanked),
    }
    activity = [row for row in overview.get("activity", []) if row[0] in analysis_period_set]
    hourly_topics, hourly_comments = [0] * 24, [0] * 24
    for _, _, hour, topic_count, comment_count, *_ in activity:
        hourly_topics[int(hour)] += int(topic_count)
        hourly_comments[int(hour)] += int(comment_count)
    activity_topics, activity_comments = sum(hourly_topics), sum(hourly_comments)
    first_cutoff = min(end, lifecycle.get("metadata", {}).get("first_reply_complete_through", end))
    tail_cutoff = min(end, lifecycle.get("metadata", {}).get("long_tail_complete_through", end))
    first_counts = defaultdict(int)
    for period, bucket, value in lifecycle.get("first_reply_rows", []):
        if period in analysis_period_set and period <= first_cutoff:
            first_counts[bucket] += int(value)
    eligible_topics = sum(first_counts.values())
    within_1h = first_counts["10m"] + first_counts["1h"]
    within_24h = within_1h + first_counts["6h"] + first_counts["24h"]
    tail = [
        row for row in lifecycle.get("long_tail_rows", [])
        if row[0] in analysis_period_set and row[0] <= tail_cutoff
    ]
    rhythm = {
        "workday_topic_share": _ratio(
            sum(row[3] for row in activity if row[1] < 5 and 9 <= row[2] < 18),
            activity_topics, 100,
        ) if activity_topics else None,
        "workday_comment_share": _ratio(
            sum(row[4] for row in activity if row[1] < 5 and 9 <= row[2] < 18),
            activity_comments, 100,
        ) if activity_comments else None,
        "within_1h_share": _ratio(within_1h, eligible_topics, 100),
        "within_24h_share": _ratio(within_24h, eligible_topics, 100),
        "response_share": _ratio(eligible_topics - first_counts["none"], eligible_topics, 100),
        "after_7d_share": _ratio(sum(row[3] for row in tail), sum(row[1] for row in tail), 100),
    }
    overview_keys = (("新增成员", "member_count"), ("帖子", "topic_count"), ("评论", "comment_count"))
    annual_overview = [
        {"name": name, "values": [round(average(year_periods[year], key)) for year in years]}
        for name, key in overview_keys
    ]
    overview_peaks = {
        name: max((average(year_periods[year], key), year) for year in years)
        for name, key in overview_keys
    }
    ai_periods = [period for period in periods if period >= "2024-10"] or periods
    # Monthly keyword rows already count each family once per title. Never sum its children.
    model_names = ("GPT", "Claude", "DeepSeek", "Gemini", "Kimi", "Qwen", "GLM")
    model_order = sorted(model_names, key=lambda name: -annual_content[years[-1], name])
    gold_periods = [period for period in periods if period >= "2024-01"] or periods
    # Compare like months on one scale, retaining the raw counts for the tooltip.
    member_periods = before + after
    member_series = []
    for label, key in overview_keys:
        baseline = average(before, key)
        if baseline:
            values = [overview_by_period[period][key] for period in member_periods]
            member_series.append({"name": label, "raw": values,
                                  "values": [_ratio(value, baseline, 100) for value in values]})
    peak_month = max(complete, key=lambda row: row["topic_count"])
    node_names = ("qna", "all4all", "jobs", "create", "life", "programmer")
    charts = {
        "monthly_posts": _chart(
            "monthly_bars", periods,
            [{"name": "帖子", "values": [row["topic_count"] for row in complete],
              "highlight": {"category": peak_month["period"],
                            "label": f"{peak_month['period']} · {peak_month['topic_count']:,} 帖"}}],
            "每月发帖量", "帖",
        ),
        "overview": _chart(
            "small_multiples", years, annual_overview, "年度月均", "/月",
            partial=partial, annotations=year_annotations,
        ),
        "members": _chart(
            "line", member_periods, member_series,
            "相对水平（实施前月均 = 100）", "指数",
            annotations=[{"category": invitation_period, "label": "2024-05 邀请码实施"}],
        ),
        "topic_comparison": _chart(
            "grouped_bar", [group_labels.get(name, name) for name in comparison_groups],
            [{"name": label, "values": [
                _ratio(count(group_counts, name, selected), denominator, 100, 2)
                for name in comparison_groups
            ]} for label, selected, denominator in (
                ("前五年", previous_periods, previous_topics), ("后五年", current_periods, current_topics)
            )],
            "同期帖子占比", "%",
        ),
        "ai_topics": _chart(
            "line", ai_periods, monthly_series(content_counts, model_order, ai_periods),
            "每月标题数", "帖",
        ),
        "ai_tools": _chart(
            "line", ai_periods,
            monthly_series(content_counts, ("Cursor", "Claude Code", "Codex"), ai_periods),
            "每月标题数", "帖",
        ),
        "gold": _chart(
            "line", gold_periods, monthly_series(content_counts, ("黄金",), gold_periods),
            "标题提到黄金的帖子数", "帖",
        ),
        "node_totals": _chart(
            "horizontal_bar", [item["node"] for item in top_nodes],
            [{"name": "帖子", "values": [item["topics"] for item in top_nodes]}],
            "帖子数", "帖", category_kind="node",
        ),
        "node_evolution": _chart(
            "line", years, annual_series(annual_nodes, node_names, 100), "同期帖子占比", "%",
            partial=partial, annotations=year_annotations, series_kind="node",
        ),
        "activity": _chart(
            "hourly_bars", [f"{hour:02d}:00" for hour in range(24)],
            [{"name": name, "values": [_ratio(value, sum(values), 100, 2) for value in values]}
             for name, values in (("帖子", hourly_topics), ("评论", hourly_comments))],
            "时段占比", "%",
        ),
    }
    for key, names in (("career", ("招聘", "面试", "裁员", "失业")),
                       ("housing", ("买房", "房价", "房贷", "租房"))):
        charts[key] = _chart(
            "line", years, annual_series(annual_tags, names), "每万帖中的话题帖子", "帖/万帖",
            partial=partial, annotations=year_annotations,
        )
    charts["finance"] = _chart(
        "line", years, annual_series(annual_groups, ("finance",), 100, group_labels),
        "同期帖子占比", "%", partial=partial, annotations=year_annotations,
    )
    charts["finance_terms"] = _chart(
        "line", years, annual_series(annual_content, ("A股", "美股", "基金")),
        "每万帖中的标题数", "帖/万帖", partial=partial, annotations=year_annotations,
    )
    charts["creation"] = _chart(
        "line", years, annual_series(annual_nodes, ("create",), 100),
        "同期帖子占比", "%", partial=partial, annotations=year_annotations, series_kind="node",
    )
    charts["creation_terms"] = _chart(
        "line", years, annual_series(annual_content, ("开源", "独立开发", "副业")),
        "每万帖中的标题数", "帖/万帖", partial=partial, annotations=year_annotations,
    )
    scale_panels = []
    threshold_counts = {}
    for key, title, metric, thresholds, maximum, unit in (
        ("view_scale", "帖子浏览", scale_data.get("post_metrics", {}).get("clicks", {}),
         (5000, 10000, 50000, 100000), all_topics, "帖"),
        ("favorite_scale", "帖子收藏", scale_data.get("post_metrics", {}).get("favorites", {}),
         (5, 20, 100, 500), all_topics, "帖"),
        ("post_thanks_scale", "帖子感谢", scale_data.get("post_metrics", {}).get("thanks", {}),
         (5, 20, 100, 500), all_topics, "帖"),
        ("comment_thanks_scale", "评论感谢", scale_data.get("comment_thanks", {}),
         (5, 20, 100, 200), all_comments, "条评论"),
    ):
        rows = _scale_rows(metric, thresholds, maximum)
        if not rows:
            continue
        threshold_counts[key] = {row["threshold"]: row["count"] for row in rows}
        name = "评论" if unit == "条评论" else "帖子"
        charts[key] = _chart(
            "horizontal_bar", [f">={row['threshold']:,} 次" for row in rows],
            [{"name": name, "values": [row["count"] for row in rows]}],
            f"{name}数", unit, category_kind="threshold",
        )
        scale_panels.append({"title": title, "chart": key,
                             "detail": f"已知 {metric['observed_count']:,} {unit}"})

    def month_index(period):
        return int(period[:4]) * 12 + int(period[5:])

    comparison_months = [month_index(period) for period in analysis_periods]
    complete_comparison = len(comparison_months) == 120 and comparison_months[-1] - comparison_months[0] == 119
    if not activity:
        charts.pop("activity")
    for chart_id, names in (
        ("overview", tuple(name for name, _ in overview_keys)),
        ("ai_tools", ("Codex",)),
        ("career", ("面试",)), ("housing", ("房贷",)),
    ):
        chart = charts[chart_id]
        for series in chart["series"]:
            if series["name"] not in names:
                continue
            eligible = [index for index, year in enumerate(chart["categories"]) if year not in partial]
            if not eligible:
                continue
            index = (chart["categories"].index(overview_peaks[series["name"]][1]) if chart_id == "overview"
                     else max(eligible, key=lambda index: series["values"][index]))
            value = series["values"][index]
            if value > 0:
                category = chart["categories"][index]
                series["highlight"] = {
                    "category": category,
                    "label": f"{category} · {value:,.0f}/月" if chart_id == "overview" else f"{category} · {series['name']}",
                }

    cases = _load_posts(source_db, period_set, group_definitions)
    selected_comments = _load_comments(source_db, analysis_period_set)

    def posts(*ids):
        return [cases[topic_id] for topic_id in ids if topic_id in cases]

    def excerpt_posts(*ids):
        return [post for post in posts(*ids) if post.get("excerpt")]

    milestones = []
    for first, last, title, terms in _KEYWORD_STAGES:
        selected = [period for period in periods if first <= period <= (last or end)]
        volume = total(selected, "topic_count")
        items = [{"label": term, "count": hits, "rate": _ratio(hits, volume, 10_000)}
                 for term in terms if (hits := count(content_counts, term, selected))]
        milestones.append({
            "period": _window(selected), "title": title,
            "items": sorted(items, key=lambda term: -term["count"]),
        })
    practice_summary = "比较 Cursor、Claude Code 和 Codex 在帖子标题中的提及量。"
    current_year = years[-1]
    city_names = ("北京", "上海", "深圳", "杭州", "广州")
    city_order = sorted(
        (name for name in city_names if count(content_counts, name, periods)),
        key=lambda name: (-count(content_counts, name, periods), name),
    )
    city_latest = sorted((name for name in city_order if annual_content[current_year, name]),
                         key=lambda name: (-annual_content[current_year, name], name))
    keyword_context = _keyword_context(
        Path(public_dir), content_counts, (*city_names, "工程师", "Java", "Python", "重置", "封号", "DeepSeek"),
    )
    ai_pairs = _ai_pairs(
        keyword_context, charts, year_periods[current_year], year_label(current_year),
        {name: count(content_counts, name, periods) for name in ("Codex", "Claude")},
    )

    def recruitment_share(name):
        item = keyword_context.get(name, {})
        jobs = item.get("nodes", {}).get("jobs")
        return _ratio(jobs, item["total"], 100) if jobs is not None else None

    city_recruitment = [f"{name} {recruitment_share(name):.1f}%" for name in city_order
                        if recruitment_share(name) is not None]
    city_findings = [{
        "title": "招聘是城市标题的重要来源",
        "text": "各城市标题中，来自招聘节点的比例：" + "、".join(city_recruitment) + "。",
    }] if city_recruitment else []
    if city_order:
        charts["city_totals"] = _chart(
            "horizontal_bar", city_order,
            [{"name": "标题", "values": [count(content_counts, name, periods) for name in city_order]}],
            "命中标题数", "帖", category_kind="city",
        )
        charts["city_evolution"] = _chart(
            "line", years, annual_series(annual_content, city_order),
            "每万帖中的城市标题", "帖/万帖", partial=partial, annotations=year_annotations,
        )
    city_summary = (
        f"{'、'.join(city_order[:2])}的累计提及量居前；{year_label(current_year)}，"
        + ("、".join(f"{name} {annual_content[current_year, name]:,} 帖" for name in city_latest[:3])
           + "。" if city_latest else "暂无这五个城市的标题记录。")
        if city_order else "当前区间暂无这五个城市的标题记录。"
    )
    language_context = [f"{name} {recruitment_share(name):.1f}%" for name in ("工程师", "Java", "Python")
                        if recruitment_share(name) is not None]
    language_findings = [{
        "title": "技术关键词与招聘帖的关联",
        "text": "标题含以下关键词的帖子中，来自招聘节点的比例分别为：" + "、".join(language_context) + "。",
    }] if language_context else []
    previous_year = str(int(current_year) - 1)

    # Compare the same calendar months, including when the latest year is incomplete.
    def matching_periods(year):
        selected = [year + period[4:] for period in year_periods[current_year]]
        return selected if all(period in period_set for period in selected) else []

    aligned_previous = matching_periods(previous_year)
    creation_summary = "对照分享创造节点的发帖占比与开源、独立开发、副业在标题中的提及频率。"
    creation_title = "分享创造与开源讨论的变化"
    if aligned_previous:
        previous_open = count(content_counts, "开源", aligned_previous)
        current_open = count(content_counts, "开源", year_periods[current_year])
        if previous_open and current_open:
            previous_total = total(aligned_previous, "topic_count")
            previous_rate = _ratio(previous_open, previous_total, 10_000)
            current_rate = _ratio(current_open, year_topics[current_year], 10_000)
            previous_create = count(node_counts, "create", aligned_previous)
            current_create = annual_nodes[current_year, "create"]
            site_delta = year_topics[current_year] - previous_total
            create_delta = current_create - previous_create
            if previous_create and create_delta > site_delta > 0:
                creation_title = (f"分享创造同比增加 {create_delta:,} 帖，"
                                  f"其他节点合计减少 {create_delta - site_delta:,} 帖")
            elif previous_create and current_create:
                previous_share = _ratio(previous_create, previous_total, 100, 2)
                current_share = _ratio(current_create, year_topics[current_year], 100, 2)
                creation_title = f"分享创造占全站发帖的比例从 {previous_share:.2f}% 变为 {current_share:.2f}%"
            creation_summary = (f"{year_label(current_year)}与上年同期对比，全站发帖量 {site_delta:+,} 帖。"
                                f"提到“开源”的标题：{previous_open:,}→{current_open:,} 帖，"
                                f"每万帖 {previous_rate}→{current_rate}，包括项目发布、推荐与求助。")

    finance_title = "投资与经济板块的发帖占比"
    finance_summary = "左图比较投资与经济板块的发帖占比，右图比较标题中不同投资品类的提及频率。"
    finance_baseline = matching_periods("2023")
    if finance_baseline and current_year > "2023":
        then = count(group_counts, "finance", finance_baseline)
        now = annual_groups[current_year, "finance"]
        then_share = _ratio(then, total(finance_baseline, "topic_count"), 100, 6)
        now_share = _ratio(now, year_topics[current_year], 100, 6)
        if then_share and now_share:
            finance_title = f"投资与经济板块的发帖占比是 2023 年同期的 {now_share / then_share:.1f} 倍"
            finance_summary = (f"{year_label(current_year)}共 {now:,} 帖，占全站 {now_share:.2f}%；"
                               f"2023 年同期为 {then:,} 帖，占 {then_share:.2f}%。")
            autumn = count(content_counts, "A股", ["2024-09", "2024-10"])
            if "2024" in years and "2024" not in partial and autumn:
                finance_summary += (f"2024 年提到 A 股的 {annual_content['2024', 'A股']} 篇帖子中，"
                                    f"{autumn} 篇集中在 9 月和 10 月。")

    gold_examples = excerpt_posts(1127383, 1127580, 1189172)
    gold_title = "黄金在帖子标题中的月度提及量"
    gold_summary = "按月统计标题中提到黄金的帖子。"
    if len(gold_examples) == 3:
        gold_title = "一笔 30 万元的黄金交易，九个月后仍有人追问"
        gold_summary = ("同一位成员连续两天发帖，先写赚了 7,700 元，再写亏了 17,000 元。"
                        "次年 1 月，另一位成员重新提起这笔交易。")
    for month in ("2025-04", "2026-01"):
        hits = content_counts[month, "黄金"]
        if hits and month in gold_periods:
            charts["gold"]["annotations"].append({"category": month, "label": f"{month} · 黄金 {hits} 帖"})
    career_peaks = [
        {"value": f"{max(item['values']):.1f}", "label": f"{item['name']}峰值 / 万帖",
         "detail": year_label(annual_rate_peak(annual_tags, item["name"]))}
        for item in charts["career"]["series"] if item["name"] in ("裁员", "失业")
    ]
    member_metrics = [{
        "value": f"{community[change]:+.1f}%", "label": label,
        "detail": f"月均 {average(before, key):,.0f} → {average(after, key):,.0f}",
    } for (label, key), change in zip(overview_keys, ("member_change", "topics_after_change", "comments_after_change"))
        if average(before, key)]
    coverage = dict(metadata.get("analysis_coverage", {}))
    analysis_note = f"{_window(analysis_periods)}。"
    apple_value = f"{topic_shifts['apple_share']:.2f}%"
    apple_comparison = (
        f"前后五年 Apple 生态帖子占比：{_ratio(count(group_counts, 'apple', previous_periods), previous_topics, 100, 2):.2f}%"
        f"→{_ratio(count(group_counts, 'apple', current_periods), current_topics, 100, 2):.2f}%；"
        if complete_comparison else f"所选区间内 Apple 生态帖子占比为 {apple_value}；"
    )
    population = []
    for value, maximum, label in (
        (scale_data.get("member_metrics", {}).get("topics", {}).get("observed_count"), all_topics, "位用户发过帖"),
        (commenter_metric.get("observed_count"), all_comments, "位用户参与评论"),
        (scale_data.get("metadata", {}).get("counts", {}).get("nodes"), all_topics, "个节点留下记录"),
    ):
        if type(value) is int and 0 < value <= maximum:
            population.append(f"{value:,} {label}")
    scale_summary = (
        "，".join(population) + "。" if population else "从浏览、收藏到感谢，查看帖子与评论的互动分布。"
    ) if scale_panels else "当前区间暂无互动规模分布。"
    saved = threshold_counts.get("favorite_scale", {}).get(100)
    appreciated = threshold_counts.get("post_thanks_scale", {}).get(100)
    scale_note = full_note
    if saved is not None and appreciated is not None:
        if population:
            scale_note += "，".join(population) + "。"
        scale_summary = f"累计收藏达到 100 次的帖子有 {saved:,} 个，获得至少 100 次感谢的有 {appreciated:,} 个。"
    hour_peaks = [max(range(24), key=lambda hour: values[hour]) for values in (hourly_topics, hourly_comments)]
    activity_title = "发帖与评论的一天"
    activity_summary = "当前窗口缺少完整的发帖或评论时段统计。"
    if activity_topics and activity_comments:
        activity_summary = (
            f"每天 {hour_peaks[0]:02d}:00–{hour_peaks[0] + 1:02d}:00 集中了 {hourly_topics[hour_peaks[0]] / activity_topics:.1%} 的帖子，"
            f"{hour_peaks[1]:02d}:00–{hour_peaks[1] + 1:02d}:00 集中了 {hourly_comments[hour_peaks[1]] / activity_comments:.1%} 的评论。"
        )
        if hour_peaks[0] == hour_peaks[1]:
            activity_summary = (
                f"每天 {hour_peaks[0]:02d}:00–{hour_peaks[0] + 1:02d}:00 集中了 {hourly_topics[hour_peaks[0]] / activity_topics:.1%} 的帖子"
                f"和 {hourly_comments[hour_peaks[1]] / activity_comments:.1%} 的评论。"
            )
        activity_title = f"周一至周五的 9 点到 18 点，集中了 {rhythm['workday_comment_share']:.1f}% 的评论"
        activity_summary = f"这 45 个小时占一周时间的 {45 / 168:.1%}。" + activity_summary

    def compact_count(value):
        if value < 10_000:
            return f"{value:,}"
        return f"{value / 10_000:.1f}".removesuffix(".0") + " 万"

    participants = metadata.get("participant_count", 0)
    authors = scale_data.get("member_metrics", {}).get("topics", {}).get("observed_count")
    participation = (f"其中 {participants - authors:,} 人只参与评论"
                     if authors and authors <= participants else "按发帖与评论账号去重")
    cover_metrics = [
        {"value": compact_count(participants), "label": "参与用户", "detail": participation},
        {"value": compact_count(all_topics), "label": "帖子", "detail": f"月均 {all_topics / len(periods):,.0f} 帖"},
        {"value": compact_count(all_comments), "label": "评论", "detail": f"月均 {all_comments / len(periods):,.0f} 条"},
    ]
    def change_text(value):
        return (f"增加 {value:.1f}%" if value > 0 else f"减少 {abs(value):.1f}%" if value < 0 else "持平")

    overview_title = "新增成员、发帖和评论的历年高峰"
    if overview_peaks["帖子"][1] == overview_peaks["评论"][1]:
        member_year = overview_peaks["新增成员"][1]
        post_year = overview_peaks["帖子"][1]
        if int(post_year) == int(member_year) + 1:
            overview_title = "月均新增成员比发帖和评论早一年达到峰值"
        else:
            overview_title = f"月均新增成员在 {member_year} 年达到峰值，发帖和评论的峰值在 {post_year} 年"

    node_title = "主要节点的发帖量与占比变化"
    node_summary = "左侧为累计发帖排名，右侧为主要节点占各年发帖量的比例。"
    latest_nodes = {key: annual_nodes[current_year, key] for key in ("create", "qna", "all4all")}
    if all(latest_nodes.values()):
        create_rank = next((i for i, row in enumerate(top_nodes, 1) if row["node"] == "create"), None)
        runner_up = max((value for (year, node), value in annual_nodes.items()
                         if year == current_year and node != "create"), default=0)
        if create_rank and create_rank > 1 and latest_nodes["create"] > runner_up:
            node_title = f"分享创造累计发帖排第 {create_rank}，{year_label(current_year)}位居第一"
        node_summary = (f"累计发帖第一的是问与答，共 {node_totals['qna']:,} 帖。"
                        if top_nodes and top_nodes[0]["node"] == "qna" else "")
        node_summary += (f"{year_label(current_year)}，分享创造 {latest_nodes['create']:,} 帖，"
                         f"问与答 {latest_nodes['qna']:,} 帖，二手交易 {latest_nodes['all4all']:,} 帖。")

    ai_title = "七个 AI 系列名称的标题提及量"
    ai_summary = "按月统计标题中提到各系列名称的帖子数。"
    model_comparison = None
    deepseek_peaks = []
    for year in (previous_year, current_year):
        value, month = max(((content_counts[period, "DeepSeek"], period) for period in ai_periods
                            if period.startswith(year)), default=(0, ""))
        if value and month in ai_periods:
            index = ai_periods.index(month)
            if (not 0 < index < len(ai_periods) - 1
                    or value <= max(content_counts[ai_periods[i], "DeepSeek"] for i in (index - 1, index + 1))):
                continue
            deepseek_peaks.append({"category": month, "label": f"{month} · DeepSeek {value} 帖"})
    charts["ai_topics"]["annotations"] = deepseek_peaks
    if aligned_previous:
        rows = [{"name": name, "previous": count(content_counts, name, aligned_previous),
                 "current": annual_content[current_year, name]} for name in model_order]
        model_comparison = {"years": [previous_year, current_year], "rows": rows}
        leader = rows[0]
        if leader["current"] > rows[1]["current"] and leader["previous"]:
            prior_rank = 1 + sum(row["previous"] > leader["previous"] for row in rows)
            tied = any(row["previous"] == leader["previous"] for row in rows[1:])
            if prior_rank > 1 and not tied:
                ai_title = f"{leader['name']} 的标题提及量从上年同期第 {prior_rank} 位升至首位"
            runner_up = rows[1]
            if runner_up["current"] > rows[2]["current"]:
                gap = leader["current"] - runner_up["current"]
                ai_summary = f"{year_label(current_year)}，{leader['name']} 领先第二名 {runner_up['name']} {gap:,} 帖。"
            else:
                ai_summary = f"{year_label(current_year)}，有 {leader['current']:,} 篇帖子提到 {leader['name']}。"
            deepseek_total = annual_content[current_year, "DeepSeek"]
            if deepseek_total and len(year_periods[current_year]) > 1:
                hits, month = max((content_counts[p, "DeepSeek"], p) for p in year_periods[current_year])
                harness = keyword_context.get("DeepSeek", {}).get("monthly", {}).get("Harness", {}).get(month)
                ai_summary += (f"提到 DeepSeek 的 {deepseek_total:,} 篇帖子中，"
                               f"{hits:,} 篇发表于 {int(month[5:])} 月（{hits / deepseek_total:.1%}）")
                ai_summary += f"，其中 {harness:,} 篇也提到 Harness。" if harness else "。"

    city_title = "五座城市的标题提及量与招聘帖占比"
    if city_order and city_latest and city_order[0] != city_latest[0]:
        city_title = f"{city_order[0]}累计提及最多，{year_label(current_year)}{city_latest[0]}居首"
    career_title = "面试与失业话题的发帖频率变化"
    career_summary = "按每万帖中的话题帖数比较招聘、面试、裁员和失业。"
    if year_topics.get("2020") and year_topics[current_year] and current_year > "2020":
        if annual_tags[current_year, "失业"] > annual_tags[current_year, "面试"]:
            career_title = f"{year_label(current_year)}，失业话题的帖子多于面试话题"
        career_summary = "；".join(
            f"{year_label(year)}，每万帖中有 {_ratio(annual_tags[year, '面试'], year_topics[year], 10_000):.1f} 帖标注“面试”，"
            f"{_ratio(annual_tags[year, '失业'], year_topics[year], 10_000):.1f} 帖标注“失业”"
            for year in ("2020", current_year)
        ) + "。"
    complete_years = [year for year in years if year not in partial and year_topics[year]]
    rental_lead = sum(annual_tags[year, "租房"] > annual_tags[year, "买房"] for year in complete_years)
    housing_title = (f"{len(complete_years)} 个完整年份中，{rental_lead} 年的租房话题帖多于买房"
                     if rental_lead else "房价、房贷与租房话题的变化")
    if (rental_lead == len(complete_years) and rental_lead > 1
            and int(complete_years[-1]) - int(complete_years[0]) + 1 == rental_lead):
        housing_title = f"{complete_years[0]} 至 {complete_years[-1]} 年，租房话题每年的帖子都比买房多"
    housing_summary = (f"{year_label(current_year)}，租房话题有 {annual_tags[current_year, '租房']:,} 帖，"
                       f"买房 {annual_tags[current_year, '买房']:,} 帖，房贷 {annual_tags[current_year, '房贷']:,} 帖。")
    if ("2023" in complete_years and annual_tags["2023", "房贷"] > annual_tags["2023", "买房"] > 0):
        housing_summary = (f"2023 年，房贷话题有 {annual_tags['2023', '房贷']} 帖，超过了买房的 "
                           f"{annual_tags['2023', '买房']} 帖。" + housing_summary)

    ai_tool_title = "Cursor、Claude Code 和 Codex 的讨论高峰"
    tool_peaks = [peak(content_counts, name) for name in ("Cursor", "Claude Code", "Codex")]
    if all(item["count"] and item["period"] in ai_periods for item in tool_peaks):
        tool_dates = [item["period"] for item in tool_peaks]
        if tool_dates[0] < tool_dates[1] < tool_dates[2]:
            ai_tool_title = "Cursor、Claude Code 和 Codex 的讨论高峰依次出现"
            peak_labels = [f"{name} {item['count']:,} 帖（{item['period']}）"
                           for name, item in zip(("Cursor", "Claude Code", "Codex"), tool_peaks)]
            practice_summary = "单月峰值：" + "、".join(peak_labels) + "。"
    response = []
    if eligible_topics:
        response = [
            {"label": label, "share": _ratio(value, eligible_topics, 100)}
            for label, value in (("1 小时内", within_1h), ("1 至 24 小时", within_24h - within_1h),
                                 ("第 2 至 7 天", eligible_topics - first_counts["none"] - within_24h),
                                 ("7 天内无回复", first_counts["none"]))
        ]

    favorite_ids = [row["id"] for row in favorites[:_RANKING_LIMIT]]
    thanked_ids = [row["id"] for row in thanked[:_RANKING_LIMIT]]
    resource_lists = favorite_ids[:3] == [1172433, 931949, 893469]
    separate_top_five = (len(favorite_ids) == len(thanked_ids) == _RANKING_LIMIT
                         and set(favorite_ids).isdisjoint(thanked_ids))
    comment_headline = (f"评论感谢榜前 100 名中，{interaction['short_comments']} 条文字评论不超过 30 个字符"
                        if len(comments) == 100 and lengths else "获感谢最多的评论")
    comment_note = (f"其中 {len(lengths)} 条有文字，长度中位数为 {median(lengths):g} 个字符。"
                    if len(comments) == 100 and lengths else "")
    apple_bars = [
        {"label": series["name"], "value": series["values"][comparison_groups.index("apple")], "unit": "%"}
        for series in charts["topic_comparison"]["series"]
    ] if complete_comparison else []
    member_bars = [{"label": "实施前", "value": members_before, "unit": " 人"},
                   {"label": "实施后", "value": members_after, "unit": " 人"}] if window_size else []
    overlap_bars = [{"label": "两榜共有", "value": overlap, "unit": " 帖"},
                    {"label": "仅上收藏榜", "value": 20 - overlap, "unit": " 帖"}] if complete_rankings else []

    def slide(slide_id, slide_type, chapter, eyebrow, title, summary, note, **extra):
        return {"id": slide_id, "type": slide_type, "chapter": chapter, "eyebrow": eyebrow,
                "title": title, "summary": summary, "note": note, **extra}

    slides = [
        slide("cover", "cover", "社区全景", "社区概览", "V2EX 看板",
              f"{_window(periods)} · {len(periods)} 个月的社区记录", "用户按发帖或评论账号去重。柱形表示各月发帖量。",
              metrics=cover_metrics, chart="monthly_posts"),
        slide("scope", "facts", "互动反馈", "参与与互动", "浏览、收藏与感谢的规模分布",
              scale_summary,
              scale_note + "占比按各项互动数已知的记录计算。",
              **({"panels": scale_panels} if scale_panels else {"definitions": [
                  {"title": "统计范围", "text": _window(periods)},
              ]})),
        slide("overview", "chart", "社区全景", "年度规模", overview_title,
              (f"近五年与此前五年相比，发帖量{change_text(community['topic_change'])}，"
               f"评论量{change_text(community['comment_change'])}。平均每帖回复从 {community['previous_avg_replies']:.1f} 条变为 {community['current_avg_replies']:.1f} 条。"
               if complete_comparison else "按各年已收录的完整月份比较月均新增成员、帖子和评论。"),
              annual_note + "月均值按各年已收录的完整月份计算。", chart="overview"),
        slide("members", "chart", "社区全景", "邀请码制度",
              (f"邀请码实施后，月均新增成员减少 {abs(community['member_change']):.1f}%"
               if window_size and community["member_change"] < 0 else "邀请码实施前后的社区参与变化"),
              (f"以 2024 年 5 月为界，前后各取 {window_size} 个月。月均新增成员从 {members_before:,.0f} 人变为 {members_after:,.0f} 人，"
               f"月均发帖量{change_text(community['topics_after_change'])}，评论量{change_text(community['comments_after_change'])}。"),
              f"实施前：{_window(before)}；实施后：{_window(after)}。各指标以实施前月均值为 100。",
              source={"label": "邀请码公告", "url": "https://www.v2ex.com/t/1037849"},
              chart="members", metrics=member_metrics),
        slide("topic-structure", "chart", "技术与创造", "话题板块",
              (f"过去十年，每百篇帖子约有 {round(topic_shifts['apple_share'])} 篇与 Apple 生态有关"
               if complete_comparison and topic_shifts["apple_share"] >= 1 else "Apple 生态与 AI 话题的十年对比"),
              (apple_comparison + f"同期 AI 与智能体板块的占比从 {count(group_counts, 'ai', previous_periods) / previous_topics:.2%} "
               f"变为 {count(group_counts, 'ai', current_periods) / current_topics:.2%}。"
               if complete_comparison and previous_topics and current_topics else "按同期全站发帖量计算各板块占比。"),
              f"前五年：{_window(previous_periods)}；后五年：{_window(current_periods)}。板块内按帖子去重。",
              chart="topic_comparison", metrics=[{
                  "value": apple_value, "label": "Apple 生态帖子份额", "detail": _window(analysis_periods),
              }], comments=[selected_comments[3972029]] if 3972029 in selected_comments else []),
        slide("keyword-timeline", "timeline", "技术与创造", "标题关键词", "从移动开发到 AI 编程，五个阶段的代表词",
              "从 2014 年的 iOS 和 Android，到生成式 AI 兴起后的 ChatGPT、DeepSeek 与 Codex。数字表示每万篇帖子中提到该词的标题数。",
              "各阶段选取四个代表词，同一标题对每个关键词只计一次。横条使用统一比例。",
              milestones=milestones, findings=language_findings),
        slide("ai-topics", "chart", "技术与创造", "AI 系列名称", ai_title, ai_summary,
              f"{_window(ai_periods)}。每帖每个系列计一次。GPT 含 GPT-4、GPT-4o、GPT-5 等，"
              "Claude 含 Opus、Sonnet 和 Mythos。ChatGPT、Claude Code 单独统计。",
              chart="ai_topics", comparison=model_comparison, post_layout="strip",
              posts=excerpt_posts(1228376, 1234521, 1256081)),
        slide("ai-tools", "chart", "技术与创造", "编程工具", ai_tool_title,
              practice_summary,
              f"{_window(ai_periods)}。每个标题对同一词只计一次。",
              chart="ai_tools", post_layout="strip", posts=posts(1145431, 1205752, 1233409)),
        slide("career", "chart", "工作与生活", "职场话题", career_title, career_summary,
              annual_note + "频率按每万篇同期帖子折算；同一帖可有多个话题。",
              chart="career", metrics=career_peaks, posts=excerpt_posts(1052339)),
        slide("finance", "facts", "投资与理财", "投资话题", finance_title, finance_summary,
              annual_note + "投资与经济板块包括投资、理财与宏观经济话题，板块内按帖子去重。",
              panels=[{"title": "投资与经济板块", "chart": "finance", "detail": "占同期全站帖子"},
                      {"title": "A 股、美股与基金", "chart": "finance_terms", "detail": "每万帖中的标题提及数"}]),
        slide("gold", "chart", "投资与理财", "黄金讨论", gold_title, gold_summary,
              f"{_window(gold_periods)}。图中按月统计标题提到黄金的帖子数，盈亏金额来自发帖人自述。",
              chart="gold", post_layout="strip", posts=gold_examples),
        slide("housing", "chart", "工作与生活", "住房话题", housing_title, housing_summary,
              annual_note + "纵轴为每万篇同期帖子中带有该话题的帖子数。",
              chart="housing", posts=excerpt_posts(985269)),
        slide("creation", "facts", "技术与创造", "分享创造", creation_title,
              creation_summary,
              annual_note + "左图为节点发帖占比，右图为每万篇全站帖子中的关键词提及数。",
              panels=[{"title": "分享创造节点", "chart": "creation", "detail": "占同期全站帖子"},
                      {"title": "创造相关标题", "chart": "creation_terms", "detail": "全站标题数 / 万帖"}]),
        slide("node-evolution", "facts", "社区全景", "节点分布", node_title, node_summary,
              annual_note + "年度份额以同期全站帖子数为分母。",
              panel_layout="comparison", panels=[
                  {"title": "累计发帖 Top 10", "chart": "node_totals", "detail": _window(periods)},
                  {"title": "年度份额变化", "chart": "node_evolution", "detail": "占同期全站帖子"},
              ]),
        slide("favorites", "posts", "互动反馈", f"帖子收藏 Top {_RANKING_LIMIT}",
              "三份资源清单占据收藏榜前三名" if resource_lists else "获收藏最多的帖子",
              (f"网站、课程与技术视频创作者三份清单合计获得 {sum(row['favorite_count'] for row in favorites[:3]):,} 次收藏，"
               "每篇都收到了上百次感谢。"
               if resource_lists and all(row.get("favorite_count") and (row.get("thank_count") or 0) >= 100
                                         for row in favorites[:3]) else "按帖子累计收藏数排名。"),
              full_note + (f"收藏榜前 20 名中，{interaction['favorite_programmer_count']} 篇来自程序员节点。"
                           if complete_rankings else "按帖子累计收藏数排序。"),
              posts=_ranking_posts(favorites, "favorite_count")),
        slide("thanks", "posts", "互动反馈", f"帖子感谢 Top {_RANKING_LIMIT}",
              "收藏与感谢榜前五名无重合" if separate_top_five else "获感谢最多的帖子",
              ("一篇追踪疫苗流向的调查帖位居榜首。排名第二和第三的作者分别分享了陪玩体验和独立游戏开发经历。"
               if thanked_ids[:3] == [473163, 1145279, 1102126] else "按帖子累计感谢数排名。"),
              full_note + (f"感谢榜前 20 名中，{interaction['thanked_life_count']} 篇来自生活节点。"
                           if complete_rankings else "按帖子累计感谢数排序。"),
              posts=_ranking_posts(thanked, "thank_count")),
        slide("comment-thanks", "facts", "互动反馈", f"评论感谢 Top {_RANKING_LIMIT}", comment_headline,
              ("排名第一的评论只用了九个字，把原帖标题中的疑问还给了发帖人。"
               if comments and comments[0]["id"] == 17121561 else "评论原文、所属帖子与获感谢次数。"),
              full_note + comment_note + "按评论累计感谢数排序，排除感谢数异常的账号 usdc。",
              comments=_ranking_comments(comments)),
        slide("rhythm", "chart" if activity else "facts", "社区全景", "活跃时段", activity_title,
              activity_summary,
              analysis_note + "按北京时间汇总。首条回复用时按发布满 7 天的帖子统计。",
              response=response,
              **({"chart": "activity"} if activity else {})),
        slide("cities", "facts", "工作与生活", "城市关键词", city_title,
              city_summary,
              annual_note + "五个城市名按标题计数，每帖每词一次，推广节点除外。年度频率按每万篇同期帖子折算。",
              **({"panel_layout": "comparison", "panels": [
                  {"title": "累计提及", "chart": "city_totals", "detail": _window(periods)},
                  {"title": "年度频率", "chart": "city_evolution", "detail": "每万篇全站帖子"},
              ], "findings": city_findings} if city_order else {"definitions": [
                  {"title": "统计城市", "text": "、".join(city_names)},
              ]})),
        slide("summary", "summary", "总结与探索", "回看社区", "社区参与、话题与互动概况",
              "Apple 生态的讨论占比、新成员与发帖量的不同变化，以及收藏和感谢榜的交集。",
              analysis_note + "邀请码实施前后各取等长月份；收藏与感谢榜按全部完整月份统计。",
              takeaways=[
                  {"number": "01", "title": "Apple 生态帖子占比", "value": apple_value, "bars": apple_bars,
                   "text": apple_comparison + "Apple、Mac 和 iOS 的讨论贯穿两个时期。",
                   "href": f"?tab=content&from={analysis_periods[0]}&to={end}&view=topics", "link": "查看话题演变",
                   },
                  {"number": "02", "title": "月均新增成员变化", "bars": member_bars,
                   "value": f"{community['member_change']:+.1f}%" if window_size and members_before else "未提供",
                   "text": f"邀请码公布前后，月均新增成员由 {members_before:,.0f} 变为 {members_after:,.0f}；同期帖子与评论变化分别为 {community['topics_after_change']:+.1f}%、{community['comments_after_change']:+.1f}%。",
                   "href": f"?tab=overview&from={analysis_periods[0]}&to={end}", "link": "查看社区规模",
                   },
                  {"number": "03", "title": "收藏与感谢榜重合帖子", "value": overlap_value, "bars": overlap_bars,
                   "text": f"两份榜单各取前 20 帖。收藏榜中有 {interaction['favorite_programmer_count']} 帖来自程序员节点，感谢榜中有 {interaction['thanked_life_count']} 帖来自生活节点。"
                           if complete_rankings else "按累计收藏数和感谢数分别取前 20 帖，统计同时上榜的帖子数。",
                   "href": f"?tab=engagement&from={periods[0]}&to={end}&postSort=favorite_count#engagement-posts",
                   "link": "比较收藏与感谢榜",
                   },
              ]),
        slide("explore", "explore", "总结与探索", "继续探索", "从趋势回到具体的帖子与评论",
              "按时间回顾社区，追踪感兴趣的话题，或从收藏和感谢榜发现值得读的帖子。",
              full_note + "数据按完整月份更新。",
              takeaways=[
                  {"number": "01", "title": "按时间回顾", "text": "查看某个月或某一年的热门话题、节点和代表帖子。",
                   "href": "?tab=overview&overview=month", "link": "月度数据",
                   "related": [{"href": "?overview=year", "link": "年度数据"},
                               {"href": "?overview=distribution", "link": "规模分布"}]},
                  {"number": "02", "title": "追踪热门讨论", "text": "对照话题、标题关键词与节点，定位发帖高峰。",
                   "href": "?tab=content&view=topic-detail&tag=DeepSeek", "link": "DeepSeek",
                   "related": [{"href": "?tab=content&view=content-detail&term=黄金", "link": "黄金"},
                               {"href": "?tab=content&view=node-detail&node=create", "link": "分享创造"}]},
                  {"number": "03", "title": "了解社区参与", "text": "查看活跃成员，以及获得最多收藏和感谢的帖子。",
                   "href": "?tab=community", "link": "成员演变",
                   "related": [{"href": "?tab=engagement&postSort=favorite_count", "link": "收藏榜"},
                               {"href": "?tab=engagement&postSort=thank_count", "link": "感谢榜"}]},
              ]),
    ]
    order = ("cover", "overview", "node-evolution", "members", "rhythm",
             "topic-structure", "keyword-timeline", "ai-topics", "ai-tools", "creation",
             "career", "cities", "housing", "finance", "gold", "scope", "favorites", "thanks",
             "comment-thanks", "summary", "explore")
    by_id = {item["id"]: item for item in slides}
    slides = [by_id[key] for key in order]
    if ai_pairs:
        slides.insert(order.index("ai-tools") + 1, slide(
            "ai-pairs", "facts", "技术与创造", "标题关键词搭配", "“重置”与 Codex，“封号”与 Claude",
            ai_pairs["summary"], f"{_window(periods)}。按标题共现次数取前五。{ai_pairs['reverse']}Claude Code 单独统计。",
            panels=ai_pairs["panels"], post_layout="strip", posts=excerpt_posts(1230673, 1256017),
        ))
    return {
        "scope": {"start_period": start, "end_period": end, "complete_months": len(periods),
                  "participants": metadata.get("participant_count", 0), "topics": all_topics,
                  "comments": all_comments, "comments_per_topic": _ratio(all_comments, all_topics),
                  "coverage": coverage},
        "nodes": top_nodes, "community": community, "topic_shifts": topic_shifts,
        "ai": {"chatgpt_peak": peak(tag_counts, "ChatGPT"), "ai_peak": peak(tag_counts, "AI"),
               "model_peak": peak(tag_counts, "模型"),
               "codex_recent": count(content_counts, "Codex", periods[-12:]),
               "agent_recent": count(content_counts, "Agent", periods[-12:]),
               "claude_code_recent": count(content_counts, "Claude Code", periods[-12:]),
               "java_recent_peak_share": recent_peak_share("Java"),
               "python_recent_peak_share": recent_peak_share("Python")},
        "interaction": interaction, "rhythm": rhythm, "slides": slides, "charts": charts,
    }
