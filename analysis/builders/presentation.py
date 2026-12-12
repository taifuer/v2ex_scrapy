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
from .topics import matches_topic_group, matching_group_topics


# Excerpts are emitted only when the locally stored body still contains them.
_POST_CASES = {
    920519: (
        "API 接入", "新接口发布后，社区很快出现可直接试用的网站。",
        "群里有大佬基于新的 API 搞了个网站",
    ),
    1022439: (
        "知识库", "从聊天扩展到内部文档、知识库管理与调用成本统计。",
        "作为自己的专属内部 AI 知识库来使用",
    ),
    1233409: (
        "额度与重置", "作者已把编码工具用于工作，额度何时恢复成为实际安排的一部分。",
        "这种随机导致工作量根本无法提前安排",
    ),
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
    931949: (
        "课程清单", "把分散的视频课程整理成清单，省下后来者寻找与筛选的时间。",
        "我自己在日常会整理、收藏一些比较有质量的课程",
    ),
    1030463: (
        "办事记录", "把一次开户经历写成流程与注意事项，留下可供查阅的经验。",
        "开了 6 张卡，一天内开了 5 张",
    ),
    1031215: (
        "租房指南", "从宽带到暴雨等居住细节，一份指南记录了租房时容易遗漏的问题。",
        "我想在深圳租到一个能痛快上网的房子。",
    ),
    473163: (
        "公共资料整理", "从公示资料收集到 CSV 整理和可视化，作者把调查过程与数据一起公开。",
        "单单是去检索，下载的过程，就足足花了 7 个多小时。",
    ),
    1102126: (
        "创作过程", "不只展示成品，也把开发取舍、发行过程与踩过的坑留给后来者。",
        "我将按时间线索将整个游戏制作和发行过程展现出来",
    ),
}

_POST_EVIDENCE = {
    920519: (
        "看官网描述说成本是 text-davinci-003 的 1/10 ，速度也快了不少。",
    ),
    1022439: (
        "支持以会话或消息为单位，计算所有大模型 API 的 Token 数和价格（美元或人民币），"
        "方便管理员进行 API 成本统计；",
    ),
    1233409: (
        "与其这样，宁可不要这种随机派糖，换周额度增加多一点点。",
    ),
    931949: (
        "南京大学《软件分析》课程 2020\n手写一个 RISC-V 编译器！初学者友好的实战课程\n"
        "南京大学软件学院编译原理课程",
    ),
    1030463: (
        "我每家分行都提前在 Google 地图上标记收藏了地点，预估了银行之间的线路，"
        "在 Notes 上记录了分行名称、地址、预约时间，提前做好了规划。",
    ),
    1031215: (
        "找公寓管理人员和本地的宽带装维人员确认能否自己拉宽带，以及实地看有没有光纤盒。",
        "对于房门是否隔音，我推荐放音频实测：1.iOS 默认闹钟「雷达」 2.人声。",
    ),
    473163: (
        "由于不是专业的医药人士，所以统一把数据整理成以下的 csv 格式\n"
        "通用名,来源,生产企业,申报企业,省,中标年份",
    ),
    1102126: (
        "所以我干脆把整个小说系统在游戏里给去掉了, 去掉之后浑身舒坦, 游戏研发进度飞速发展.",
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


def _codex_cooccurrence(public_dir: Path, periods: set[str]) -> dict:
    index = _read_json(public_dir / "dynamic-content-hotspots-index.json")
    entry = index.get("terms", {}).get("Codex", {})
    bucket = entry.get("bucket")
    if not bucket:
        return {}
    detail = _read_json(public_dir / f"dynamic-content-term-details-{bucket}.json")
    detail = detail.get("details", {}).get("Codex", {})
    rows = detail.get("rows", [])
    # related_terms is an all-period aggregate, not a monthly series. Never
    # relabel it as cutoff-safe if the shard also contains excluded months.
    if not rows or any(row[0] not in periods for row in rows):
        return {}
    total = sum(int(row[2]) for row in rows)
    if total != detail.get("total"):
        return {}
    related = dict(detail.get("related_terms", []))
    if not all(term in related for term in ("额度", "重置")):
        return {}
    return {"total": total, "额度": int(related["额度"]), "重置": int(related["重置"])}


def _keyword_node_context(public_dir: Path, counts: dict, names: tuple[str, ...]) -> dict:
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
        # Node lists are all-period aggregates. Do not reuse them for a narrower window.
        if not total or actual != expected or detail.get("total") != total:
            continue
        nodes = dict(detail.get("nodes", []))
        if any(type(value) is not int or not 0 <= value <= total for value in nodes.values()):
            continue
        if sum(nodes.values()) > total:
            continue
        result[name] = {"total": total, "nodes": nodes}
    return result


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


def _ranking_posts(rows, metric, cases):
    label = "收藏" if metric == "favorite_count" else "感谢"
    notes = {
        1172433: "一份成人向站点收藏清单。",
        893469: "把技术视频创作者整理成推荐清单，与课程清单一起出现在收藏榜前列。",
        1145279: "一篇记录陪玩、搭子与地陪体验的长帖。",
    }
    result = []
    for row in rows[:3]:
        date = datetime.fromtimestamp(row["create_at"], LOCAL_TIMEZONE).strftime("%Y-%m-%d") if row.get("create_at") else row.get("period", "")
        post = {
            "id": row["id"], "title": row.get("title", f"帖子 #{row['id']}"),
            "node": row.get("node", ""), "date": date,
            "clicks": _known(row.get("clicks")), "favorites": _known(row.get("favorite_count")),
            "thanks": _known(row.get("thank_count")), "replies": _known(row.get("reply_count")),
            "url": f"https://www.v2ex.com/t/{row['id']}",
            "note": notes.get(row["id"], ""),
            **{key: value for key, value in cases.get(row["id"], {}).items() if key in ("note", "excerpt", "evidence")},
            "badge": f"{label}第 {len(result) + 1} 名", "selection": f"{label} Top 3",
            "rank": len(result) + 1, "ranking_metric": "favorites" if metric == "favorite_count" else "thanks",
        }
        post[post["ranking_metric"]] = _known(row.get(metric, row.get("value")))
        result.append(post)
    return result


def _ranking_comments(source_db, rows, periods):
    candidates = []
    seen = set()
    for row in sorted(rows, key=lambda item: (-(item.get("thank_count") or 0), -item["id"])):
        if (row["id"] in seen or str(row.get("commenter", "")).casefold() == "usdc"
                or _record_period(row) not in periods or (row.get("thank_count") or 0) <= 0):
            continue
        seen.add(row["id"])
        candidates.append(row)
        if len(candidates) == 3:
            break
    if not candidates:
        return []
    ids = [row["id"] for row in candidates]
    source = {row["id"]: row for row in _source_rows(
        source_db,
        f"SELECT c.id, t.content FROM comment c JOIN topic t ON t.id=c.topic_id WHERE c.id IN ({','.join('?' for _ in ids)})", ids,
    )}
    contexts = {
        17121561: ("饺子", "原帖谈到母亲询问是否寄饺子，作者不想再被反复询问。评论把原帖标题的疑问转回给作者。"),
        11150263: ("", "原帖用图片展示接手的数据库表；这条评论逐项猜测字段含义。"),
        5432223: ("转", "原帖记录误转账后，对方主动退回款项；这条评论来自收款人，回应大家的感谢。"),
    }
    result = []
    for row in candidates:
        text = comment_prose_text(row.get("content"))
        note = ""
        required, context = contexts.get(row["id"], (None, None))
        body = comment_text(source.get(row["id"], {}).get("content", ""))
        if context and row["id"] in source and (not required or required in body):
            note = context
        result.append({
            "id": row["id"], "topic_id": row["topic_id"], "username": row.get("commenter", ""),
            "date": datetime.fromtimestamp(row["create_at"], LOCAL_TIMEZONE).strftime("%Y-%m-%d") if row.get("create_at") else row.get("period", ""),
            "text": text[:500] + ("…" if len(text) > 500 else "") if text else "评论仅含媒体或原文未收录，请查看原帖。",
            "thanks": row["thank_count"], "topic_title": row.get("topic_title", ""),
            "url": f"https://www.v2ex.com/t/{row['topic_id']}#r_{row['id']}",
            "label": f"感谢第 {len(result) + 1} 名", "note": note,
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
    comments = [comment for comment in engagement.get("top_comments", [])
                if _record_period(comment) in period_set][:100]
    lengths = sorted(len(comment_prose_text(comment.get("content"))) for comment in comments)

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
        "comment_sample_size": len(comments),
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
    ai_periods = [period for period in periods if period >= "2022-12"]
    tool_periods = [period for period in periods if period >= "2024-01"]
    member_periods = [period for period in periods if "2023-05" <= period <= "2025-04"]
    node_names = ("qna", "all4all", "jobs", "create", "life", "programmer")
    charts = {
        "overview": _chart(
            "small_multiples", years, annual_overview, "年度月均", "/月",
            partial=partial, annotations=year_annotations,
        ),
        "members": _chart(
            "line", member_periods,
            [{"name": "新增成员", "values": [total([period], "member_count") for period in member_periods]}],
            "新增成员", "人", annotations=[{"category": invitation_period, "label": "邀请码制度公布"}],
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
            "line", ai_periods, monthly_series(tag_counts, ("ChatGPT", "AI", "模型"), ai_periods),
            "原始话题帖子数", "帖",
        ),
        "ai_tools": _chart(
            "line", tool_periods,
            monthly_series(content_counts, ("Codex", "Agent", "Claude Code", "Cursor", "DeepSeek"), tool_periods),
            "命中关键词的标题数", "帖",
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
        "line", years, annual_series(annual_content, ("股票", "基金", "黄金")),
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
        name = "评论" if unit == "条评论" else "帖子"
        charts[key] = _chart(
            "horizontal_bar", [f">={row['threshold']:,} 次" for row in rows],
            [{"name": name, "values": [row["count"] for row in rows]}],
            f"{name}数", unit, category_kind="threshold",
        )
        scale_panels.append({"title": title, "chart": key,
                             "detail": f"已知 {metric['observed_count']:,} {unit}"})
    comparison_months = [int(period[:4]) * 12 + int(period[5:]) for period in analysis_periods]
    complete_comparison = len(comparison_months) == 120 and comparison_months[-1] - comparison_months[0] == 119
    if not activity:
        charts.pop("activity")
    for chart_id, names in (
        ("overview", tuple(name for name, _ in overview_keys)),
        ("ai_topics", ("ChatGPT",)), ("ai_tools", ("Codex",)),
        ("career", ("面试",)), ("housing", ("房贷",)), ("finance", (group_labels.get("finance", "finance"),)),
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
        milestones.append({
            "period": _window(selected), "title": title,
            "items": [{"label": term, "count": count(content_counts, term, selected)} for term in terms
                      if count(content_counts, term, selected) > 0],
        })
    cooccurrence = _codex_cooccurrence(Path(public_dir), period_set)
    practice_summary = (
        f"全期 {cooccurrence['total']:,} 个 Codex 标题中，{cooccurrence['额度']:,} 个提到额度、"
        f"{cooccurrence['重置']:,} 个提到重置。"
        if cooccurrence else "从试用接口、搭建知识库到等待额度恢复，三篇帖子记录实际使用环节。"
    )
    cooccurrence_note = (
        "共现按同一标题同时提到 Codex 和该词的帖子数统计。" if cooccurrence else ""
    )
    current_year = years[-1]
    city_names = ("北京", "上海", "深圳", "杭州", "广州")
    city_order = sorted(
        (name for name in city_names if count(content_counts, name, periods)),
        key=lambda name: (-count(content_counts, name, periods), name),
    )
    city_latest = sorted((name for name in city_order if annual_content[current_year, name]),
                         key=lambda name: (-annual_content[current_year, name], name))
    keyword_context = _keyword_node_context(
        Path(public_dir), content_counts, (*city_names, "工程师", "Java", "Python"),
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
    aligned_previous = [previous_year + period[4:] for period in year_periods[current_year]]
    open_source_findings = []
    creation_title = "分享创造与开源讨论的变化"
    if all(period in period_set for period in aligned_previous):
        previous_open = count(content_counts, "开源", aligned_previous)
        current_open = count(content_counts, "开源", year_periods[current_year])
        if previous_open and current_open:
            previous_rate = _ratio(previous_open, total(aligned_previous, "topic_count"), 10_000)
            current_rate = _ratio(current_open, year_topics[current_year], 10_000)
            comparison_label = year_label(current_year).replace(current_year, f"{previous_year}→{current_year}", 1)
            previous_share = _ratio(count(node_counts, "create", aligned_previous), total(aligned_previous, "topic_count"), 100, 2)
            current_share = _ratio(count(node_counts, "create", year_periods[current_year]), year_topics[current_year], 100, 2)
            creation_title = f"分享创造占全站发帖的比例从 {previous_share:.2f}% 变为 {current_share:.2f}%"
            open_source_findings = [{
                "title": ("“开源”的标题提及频率同比上升" if current_rate > previous_rate
                          else "“开源”的标题提及量与频率"),
                "text": f"{comparison_label} 同期对比：“开源”标题 {previous_open:,}→{current_open:,} 帖，"
                        f"每万帖 {previous_rate}→{current_rate}。"
                        "这些帖子包括项目发布、推荐与求助。",
            }]
    finance_metrics = [{
        "value": f"{annual_groups[year, 'finance']:,}", "label": year_label(year),
        "detail": f"占同期 {_ratio(annual_groups[year, 'finance'], year_topics[year], 100, 2):.2f}%",
    } for year in ("2023", "2025") if year in years]
    model_comparison = (
        f"2023 年至 2025 年，话题帖子数由 {annual_tags['2023', '模型']:,} 降至 {annual_tags['2025', '模型']:,}，"
        f"标题提及数由 {annual_content['2023', '模型']:,} 增至 {annual_content['2025', '模型']:,}。"
        if all(year in years and year not in partial for year in ("2023", "2025"))
        else "话题按帖子标签计数，标题提及按关键词计数。"
    )
    career_peaks = [
        {"value": f"{max(item['values']):.1f}", "label": f"{item['name']}峰值 / 万帖",
         "detail": year_label(annual_rate_peak(annual_tags, item["name"]))}
        for item in charts["career"]["series"] if item["name"] in ("裁员", "失业")
    ]
    member_metrics = [{
        "value": f"{community[key]:+.1f}%", "label": label,
        "detail": f"前后各 {window_size} 个完整月份的月均变化",
    } for key, label in (("member_change", "新增成员"), ("topics_after_change", "帖子"), ("comments_after_change", "评论"))] if window_size else []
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
    hour_peaks = [max(range(24), key=lambda hour: values[hour]) for values in (hourly_topics, hourly_comments)]
    activity_title = (
        f"{hour_peaks[0]:02d} 点是发帖与评论的共同高峰" if activity_topics and activity_comments and hour_peaks[0] == hour_peaks[1]
        else "发帖与评论的一天"
    )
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
        activity_summary += f"周一至周五 9:00 至 18:00 占一周时间的 {45 / 168:.1%}，贡献了 {rhythm['workday_comment_share']:.1f}% 的评论。"

    def compact_count(value):
        if value < 10_000:
            return f"{value:,}"
        return f"{value / 10_000:.1f}".removesuffix(".0") + " 万"


    def slide(slide_id, slide_type, chapter, eyebrow, title, summary, note, **extra):
        return {"id": slide_id, "type": slide_type, "chapter": chapter, "eyebrow": eyebrow,
                "title": title, "summary": summary, "note": note, **extra}

    slides = [
        slide("cover", "cover", "社区全景", "社区概览", "V2EX 看板",
              f"{periods[0][:4]} 年至 {end[:4]} 年社区数据概览", full_note,
              metrics=[{"value": compact_count(metadata.get("participant_count", 0)), "label": "参与用户"},
                       {"value": compact_count(all_topics), "label": "帖子"},
                       {"value": compact_count(all_comments), "label": "评论"}],
              definitions=[
                  {"title": "参与", "text": "邀请码实施前后的月均新增成员、发帖量与评论量。"},
                  {"title": "话题", "text": "Apple 生态的长期占比与 AI 编程工具的兴起。"},
                  {"title": "互动", "text": "收藏榜与感谢榜的重合程度及内容差异。"},
              ]),
        slide("scope", "facts", "社区全景", "参与与互动", "浏览、收藏与感谢的规模分布",
              scale_summary,
              full_note + "每行显示累计达到该次数的帖子或评论数，占比以互动数已知的记录为基数。",
              **({"panels": scale_panels} if scale_panels else {"definitions": [
                  {"title": "统计范围", "text": _window(periods)},
              ]})),
        slide("overview", "chart", "社区全景", "年度规模", "历年月均新增成员、发帖量与评论量",
              (f"近十年中，后五年相较前五年的发帖量变化为 {community['topic_change']:+.1f}%，评论量变化为 {community['comment_change']:+.1f}%。"
               f"平均每帖回复从 {community['previous_avg_replies']:.1f} 条变为 {community['current_avg_replies']:.1f} 条。"
               if complete_comparison else "按各年已收录的完整月份比较月均新增成员、帖子和评论。"),
              annual_note + "月均值按各年已收录的完整月份计算。", chart="overview"),
        slide("members", "chart", "社区特征", "成员增长", "邀请码实施前后的社区参与变化",
              f"月均新增成员由 {members_before:,.0f} 人变为 {members_after:,.0f} 人，月均发帖量和评论量分别变化 {community['topics_after_change']:+.1f}% 和 {community['comments_after_change']:+.1f}%。",
              f"实施前：{_window(before)}；实施后：{_window(after)}。邀请码公告：V2EX #1037849，2024-05。",
              chart="members", metrics=member_metrics),
        slide("topic-structure", "chart", "社区特征", "讨论构成", "Apple 生态相关帖子的占比约为一成",
              apple_comparison + "同期，AI 与智能体、城市与生活、产品与创造板块的帖子占比均上升。",
              f"前五年：{_window(previous_periods)}；后五年：{_window(current_periods)}。板块内按帖子去重。",
              chart="topic_comparison", metrics=[{
                  "value": apple_value, "label": "Apple 生态帖子份额", "detail": _window(analysis_periods),
              }], comments=[selected_comments[3972029]] if 3972029 in selected_comments else []),
        slide("keyword-timeline", "timeline", "社区特征", "关键词演变", "从移动开发到 AI 编码工具",
              "各阶段的高频标题关键词涵盖招聘、疫情、硬件产品和 AI 编程工具。",
              full_note + "数字为各阶段标题提到该关键词的帖子数。",
              milestones=milestones, findings=language_findings),
        slide("ai-topics", "chart", "AI 与工具", "原始话题", "ChatGPT 与 AI 话题的月度发帖高峰",
              f"ChatGPT 话题在 {peak(tag_counts, 'ChatGPT')['period']} 达到月度峰值（{peak(tag_counts, 'ChatGPT')['count']:,} 帖），AI 话题在 {peak(tag_counts, 'AI')['period']} 达到峰值（{peak(tag_counts, 'AI')['count']:,} 帖）。",
              f"{_window(ai_periods)}；按话题统计各月帖子数，同一帖子可包含多个话题。",
              chart="ai_topics",
              findings=[{"title": "“模型”话题与标题关键词对比", "text": model_comparison}]),
        slide("ai-tools", "chart", "AI 与工具", "标题关键词", "模型与编程工具的标题提及量",
              practice_summary,
              f"{_window(tool_periods)}；每帖每词计一次，Agent 包含同义写法。" + cooccurrence_note,
              chart="ai_tools", post_layout="strip", posts=posts(920519, 1022439, 1233409)),
        slide("career", "chart", "工作与生活", "工作话题", "面试高峰之后，裁员与失业更常被提及",
              "2020 年，面试话题的发帖频率达到高点。此后，裁员与失业相关话题的发帖频率上升。",
              annual_note + "频率按每万篇同期帖子折算；同一帖可有多个话题。",
              chart="career", metrics=career_peaks, posts=excerpt_posts(1052339)),
        slide("finance", "facts", "工作与生活", "投资理财", "理财讨论在社区中的份额上升",
              "；".join(f"{item['label']} {item['value']} 帖，{item['detail']}" for item in finance_metrics) or "查看投资与经济板块的年度份额，以及具体投资对象的标题变化。",
              annual_note + "左图为板块帖子占全站的比例；右图为每万篇全站帖子中提及各投资对象的标题数。",
              panels=[{"title": "投资与经济板块", "chart": "finance", "detail": "占同期全站帖子"},
                      {"title": "具体投资对象", "chart": "finance_terms", "detail": "全站标题数 / 万帖"}]),
        slide("housing", "chart", "工作与生活", "住房话题", "房价、房贷与租房话题的变化",
              "房贷话题在 2023 年出现高峰，买房与房价话题的发帖频率在 2025 年回升。",
              annual_note + "纵轴为每万篇同期帖子中带有该话题的帖子数。",
              chart="housing", posts=excerpt_posts(985269)),
        slide("creation", "facts", "创造与分享", "分享创造", creation_title,
              open_source_findings[0]["text"] if open_source_findings else "对照分享创造节点份额与开源、独立开发、副业标题的年度频率。",
              annual_note + "左图为节点发帖占比，右图为每万篇全站帖子中的关键词提及数。",
              panels=[{"title": "分享创造节点", "chart": "creation", "detail": "占同期全站帖子"},
                      {"title": "创造相关标题", "chart": "creation_terms", "detail": "全站标题数 / 万帖"}]),
        slide("node-evolution", "facts", "社区全景", "节点分布", "主要节点的发帖量与占比变化",
              "问与答和招聘的发帖份额下降，分享创造的份额上升。",
              annual_note + "年度份额以同期全站帖子数为分母。",
              panel_layout="comparison", panels=[
                  {"title": "累计发帖 Top 10", "chart": "node_totals", "detail": _window(periods)},
                  {"title": "年度份额变化", "chart": "node_evolution", "detail": "占同期全站帖子"},
              ]),
        slide("favorites", "posts", "互动反馈", "收藏 Top 3", "收藏榜前三名均为资源汇总帖",
              "成人向资源清单排在首位，随后是课程清单与技术创作者推荐。",
              full_note + "按帖子累计收藏数排序。",
              posts=_ranking_posts(favorites, "favorite_count", cases)),
        slide("thanks", "posts", "互动反馈", "帖子感谢 Top 3", "帖子感谢榜前三名：调查、体验与创作",
              "三篇帖子分别记录了疫苗流向调查、陪玩与地陪体验、独立游戏开发经历。",
              full_note + "按帖子累计感谢数排序。",
              posts=_ranking_posts(thanked, "thank_count", cases)),
        slide("comment-thanks", "facts", "互动反馈", "评论感谢 Top 3", "获感谢最多的三条评论",
              "按累计感谢数排序，列出评论原文、所属帖子和发布时间。",
              full_note + "按评论累计感谢数排序，排除感谢数异常的账号 usdc。",
              comments=_ranking_comments(source_db, engagement.get("top_comments", []), period_set)),
        slide("rhythm", "chart" if activity else "facts", "社区特征", "活跃时段", activity_title,
              activity_summary,
              analysis_note + "北京时间，按小时汇总。发帖和评论的占比分别以各自全天总数为分母。",
              **({"chart": "activity"} if activity else {})),
        slide("cities", "facts", "城市与生活", "城市标题", "五座城市的标题提及量与招聘帖占比",
              city_summary,
              annual_note + "五个城市名按标题计数，每帖每词一次，推广节点除外。年度频率按每万篇同期帖子折算。",
              **({"panel_layout": "comparison", "panels": [
                  {"title": "累计提及", "chart": "city_totals", "detail": _window(periods)},
                  {"title": "年度频率", "chart": "city_evolution", "detail": "每万篇全站帖子"},
              ], "findings": city_findings} if city_order else {"definitions": [
                  {"title": "统计城市", "text": "、".join(city_names)},
              ]})),
        slide("summary", "summary", "总结与探索", "回看社区", "社区参与、话题与互动概况",
              "按近十年的话题占比、邀请码实施前后的成员变化及历年累计互动排名汇总。",
              analysis_note + "邀请码实施前后各取等长月份；收藏与感谢榜按全部完整月份统计。",
              takeaways=[
                  {"number": "01", "title": "Apple 生态帖子占比", "value": apple_value,
                   "text": apple_comparison + "Apple、Mac 和 iOS 的讨论贯穿两个时期。",
                   "href": f"?tab=content&from={analysis_periods[0]}&to={end}&view=topics", "link": "查看话题演变",
                   },
                  {"number": "02", "title": "月均新增成员变化",
                   "value": f"{community['member_change']:+.1f}%" if window_size and members_before else "未提供",
                   "text": f"邀请码公布前后，月均新增成员由 {members_before:,.0f} 变为 {members_after:,.0f}；同期帖子与评论变化分别为 {community['topics_after_change']:+.1f}%、{community['comments_after_change']:+.1f}%。",
                   "href": f"?tab=overview&from={analysis_periods[0]}&to={end}", "link": "查看社区规模",
                   },
                  {"number": "03", "title": "收藏与感谢榜重合帖子", "value": overlap_value,
                   "text": f"两份榜单各取前 20 帖。收藏榜中有 {interaction['favorite_programmer_count']} 帖来自程序员节点，感谢榜中有 {interaction['thanked_life_count']} 帖来自生活节点。"
                           if complete_rankings else "按累计收藏数和感谢数分别取前 20 帖，统计同时上榜的帖子数。",
                   "href": f"?tab=engagement&from={periods[0]}&to={end}&postSort=favorite_count#engagement-posts",
                   "link": "比较收藏与感谢榜",
                   },
              ]),
        slide("explore", "explore", "总结与探索", "继续探索", "专题数据与相关帖子",
              "按标题关键词、节点和互动排名浏览相关帖子。",
              full_note + "搜索覆盖已收录的话题、标题关键词、节点和部分活跃成员。",
              takeaways=[
                  {"number": "01", "title": "编程工具", "text": "比较不同工具的标题提及量及高峰月份的代表帖子。",
                   "href": "?tab=content&view=content-detail&term=Codex", "link": "查看 Codex"},
                  {"number": "02", "title": "城市与就业", "text": "对照北京、上海等城市的招聘与生活类帖子数量。",
                   "href": "?tab=content&view=content-detail&term=%E5%8C%97%E4%BA%AC", "link": "查看北京"},
                  {"number": "03", "title": "收藏与感谢榜单", "text": "比较两个榜单的热门帖子、所属节点和原帖评论。",
                   "href": "?tab=engagement&postSort=favorite_count", "link": "查看互动榜单"},
              ]),
    ]
    order = ("cover", "scope", "overview", "node-evolution", "members", "rhythm", "topic-structure", "keyword-timeline",
             "ai-topics", "ai-tools", "career", "cities", "housing", "finance", "creation",
             "favorites", "thanks", "comment-thanks", "summary", "explore")
    by_id = {item["id"]: item for item in slides}
    slides = [by_id[key] for key in order]
    for item in slides:
        if item["id"] == "cities":
            item["chapter"] = "工作与生活"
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
