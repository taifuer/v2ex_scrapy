#!/usr/bin/env python3
import argparse
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis.content_hotspots import (  # noqa: E402
    EXCLUDED_NODES,
    EMAIL_RE,
    URL_RE,
    _confirmed_detail_terms,
    cached_title_tokens,
    content_family_config,
    expand_content_families,
    normalize_title_text,
    sync_title_token_cache,
)
from analysis.publication import connect_public_source  # noqa: E402


ANALYSIS_DIR = ROOT / "analysis"
SOURCE_DB = ROOT / "v2ex.sqlite"
PUBLIC_DIR = ANALYSIS_DIR / "v2ex-analysis" / "public"
DEFAULT_OUTPUT = ANALYSIS_DIR / "tokenizer_audits" / "candidates.json"
LOCAL_TIMEZONE = timezone(timedelta(hours=8))
MIN_VALID_CREATE_AT = 1262304000


def period_of(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, LOCAL_TIMEZONE).strftime("%Y-%m")


def previous_period(period: str, months: int) -> str:
    year, month = map(int, period.split("-"))
    absolute = year * 12 + month - 1 - months
    return f"{absolute // 12:04d}-{absolute % 12 + 1:02d}"


def literal_matcher(indexed_terms: set[str], aliases: dict[str, list[str]]):
    """An independent literal check for the latest month, not another tokenizer."""
    names = {}
    for term in sorted(indexed_terms):
        for spelling in [term, *aliases.get(term, [])]:
            names[spelling.casefold()] = term
    patterns = []
    for spelling in sorted(names, key=lambda s: (-len(s), s)):
        start = r"(?<![a-z0-9])" if spelling[0].isascii() else ""
        end = r"(?![a-z0-9])" if spelling[-1].isascii() else ""
        patterns.append(start + re.escape(spelling) + end)
    pattern = re.compile("|".join(patterns) or r"(?!)")

    def matches(title: str) -> set[str]:
        plain = EMAIL_RE.sub(" ", URL_RE.sub(" ", normalize_title_text(title)))
        text = " ".join(plain.casefold().split())
        return {names[m.group()] for m in pattern.finditer(text)}

    return matches


def collect_candidates(
    source_db: Path,
    token_cache: Path,
    indexed_terms: set[str],
    configured_terms: set[str],
    default_end_period: str,
    min_count: int,
    min_authors: int,
    min_nodes: int,
    limit: int,
    coverage: dict | None = None,
    *,
    member_families: dict[str, str] | None = None,
    aliases: dict[str, list[str]] | None = None,
    grouped_terms: set[str] | None = None,
    review: dict | None = None,
) -> list[dict]:
    current_start = previous_period(default_end_period, 11)
    previous_start = previous_period(default_end_period, 23)
    previous_end = previous_period(default_end_period, 12)
    source = connect_public_source(source_db)
    source.row_factory = sqlite3.Row
    source.execute(
        "ATTACH DATABASE ? AS token_cache", (f"file:{token_cache}?mode=ro",)
    )
    query = """
        SELECT topic.id, topic.author, topic.title, topic.node, topic.create_at,
               cached.tokens AS cached_tokens
        FROM topic
        JOIN token_cache.title_tokens AS cached ON cached.topic_id = topic.id
        WHERE topic.clicks >= 0 AND topic.create_at >= ? AND topic.title != ''
        ORDER BY topic.id
    """
    counts = Counter()
    current_counts = Counter()
    previous_counts = Counter()
    period_counts: dict[str, Counter] = defaultdict(Counter)
    current_total = 0
    previous_total = 0
    eligible_titles = 0
    covered_titles = 0
    indexed_assignments = 0
    families = member_families or {}
    recent_start = previous_period(default_end_period, 3)
    indexed_counts = Counter()
    monthly_counts = Counter()
    monthly_authors = defaultdict(set)
    monthly_nodes = defaultdict(set)
    monthly_samples = defaultdict(lambda: deque(maxlen=3))
    literal_misses = Counter()
    miss_samples = defaultdict(lambda: deque(maxlen=3))
    find_literals = literal_matcher(indexed_terms, aliases or {})
    case_names = {term.casefold(): term for term in indexed_terms}
    case_variants = Counter()
    for row in source.execute(query, (MIN_VALID_CREATE_AT,)):
        period = period_of(row["create_at"])
        if period > default_end_period or (row["node"] or "").casefold() in EXCLUDED_NODES:
            continue
        row_terms = expand_content_families(cached_title_tokens(row), families)
        indexed = row_terms & indexed_terms
        terms = row_terms - indexed_terms
        eligible_titles += 1
        covered_titles += int(bool(indexed))
        indexed_assignments += len(indexed)
        if review is not None:
            indexed_counts.update(indexed)
            case_variants.update({
                (term, case_names[term.casefold()]) for term in terms
                if term.casefold() in case_names and case_names[term.casefold()] not in indexed
            })
            if period == default_end_period:
                for term in terms:
                    monthly_counts[term] += 1
                    if row["author"]:
                        monthly_authors[term].add(row["author"])
                    if row["node"]:
                        monthly_nodes[term].add(row["node"])
                    monthly_samples[term].append(row["id"])
                for term in find_literals(row["title"]) - indexed:
                    literal_misses[term] += 1
                    miss_samples[term].append(row["id"])
        counts.update(terms)
        for term in terms:
            period_counts[term][period] += 1
        if current_start <= period <= default_end_period:
            current_total += 1
            current_counts.update(terms)
        elif previous_start <= period <= previous_end:
            previous_total += 1
            previous_counts.update(terms)

    if review is not None:
        # A lower review threshold surfaces new words before the yearly list.
        # It never changes the eligibility thresholds for the published index.
        rising = []
        for term, count in monthly_counts.items():
            if count < 5 or len(monthly_authors[term]) < 3 or len(monthly_nodes[term]) < 2:
                continue
            previous = sum(n for month, n in period_counts[term].items()
                           if recent_start <= month < default_end_period)
            if count * 3 < previous * 2:
                continue
            rising.append({"term": term, "titles": count, "previous_3m": previous,
                           "first_seen": min(period_counts[term]), "ids": list(monthly_samples[term])})
        review.update({
            "period": default_end_period,
            "rising_unindexed": sorted(rising, key=lambda r: (-r["titles"], r["term"]))[:limit],
            "case_variants": [
                {"variant": variant, "term": term, "titles": count}
                for (variant, term), count in sorted(case_variants.items(), key=lambda x: (-x[1], x[0]))[:limit]
            ],
            "literal_misses": [
                {"term": term, "titles": count, "ids": list(miss_samples[term])}
                for term, count in sorted(literal_misses.items(), key=lambda x: (-x[1], x[0]))[:limit]
            ],
            "ungrouped": [
                {"term": term, "titles": indexed_counts[term]}
                for term in sorted(indexed_terms - (grouped_terms or set()),
                                   key=lambda t: (-indexed_counts[t], t))[:limit]
            ],
        })
    eligible = {term for term, count in counts.items() if count >= min_count}
    authors: dict[str, set[str]] = defaultdict(set)
    nodes: dict[str, set[str]] = defaultdict(set)
    author_counts: dict[str, Counter] = defaultdict(Counter)
    node_counts: dict[str, Counter] = defaultdict(Counter)
    indexed_cooccurrences: dict[str, Counter] = defaultdict(Counter)
    examples: dict[str, deque] = defaultdict(lambda: deque(maxlen=3))
    for row in source.execute(query, (MIN_VALID_CREATE_AT,)):
        period = period_of(row["create_at"])
        if period > default_end_period or (row["node"] or "").casefold() in EXCLUDED_NODES:
            continue
        row_terms = expand_content_families(cached_title_tokens(row), families)
        indexed = row_terms & indexed_terms
        for term in row_terms & eligible:
            if row["author"]:
                authors[term].add(row["author"])
                author_counts[term][row["author"]] += 1
            if row["node"]:
                nodes[term].add(row["node"])
                node_counts[term][row["node"]] += 1
            indexed_cooccurrences[term].update(indexed)
            examples[term].append(
                {"id": int(row["id"]), "period": period, "title": row["title"]}
            )
    source.close()

    if coverage is not None:
        coverage.update(
            {
                "eligible_titles": eligible_titles,
                "covered_titles": covered_titles,
                "coverage_rate": round(covered_titles / max(1, eligible_titles), 4),
                "indexed_term_assignments": indexed_assignments,
                "average_indexed_terms_per_title": round(
                    indexed_assignments / max(1, eligible_titles), 4
                ),
            }
        )

    rows = []
    for term in eligible:
        if len(authors[term]) < min_authors or len(nodes[term]) < min_nodes:
            continue
        current = current_counts[term]
        previous = previous_counts[term]
        recent_share = current / max(1, current_total) * 10_000
        previous_share = previous / max(1, previous_total) * 10_000
        closest_term, closest_count = ("", 0)
        if indexed_cooccurrences[term]:
            closest_term, closest_count = indexed_cooccurrences[term].most_common(1)[0]
        peak_period, peak_count = max(
            period_counts[term].items(), key=lambda item: (item[1], item[0])
        )
        rows.append(
            {
                "term": term,
                "titles": counts[term],
                "authors": len(authors[term]),
                "nodes": len(nodes[term]),
                "recent_12m": current,
                "previous_12m": previous,
                "change": current - previous,
                "recent_share_per_10k": round(recent_share, 3),
                "previous_share_per_10k": round(previous_share, 3),
                "share_change_per_10k": round(recent_share - previous_share, 3),
                "active_periods": len(period_counts[term]),
                "peak_period": peak_period,
                "peak_count": peak_count,
                "top_author_share": round(
                    max(author_counts[term].values(), default=0) / counts[term], 4
                ),
                "top_node_share": round(
                    max(node_counts[term].values(), default=0) / counts[term], 4
                ),
                "closest_indexed_term": closest_term,
                "closest_indexed_overlap": round(closest_count / counts[term], 4),
                "configured": term in configured_terms,
                "examples": list(reversed(examples[term])),
            }
        )
    rows.sort(
        key=lambda item: (
            -item["titles"],
            -item["authors"],
            item["term"].casefold(),
            item["term"],
        )
    )
    return rows[:limit]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Find stable title terms that are tokenized but not indexed"
    )
    parser.add_argument("--source-db", type=Path, default=SOURCE_DB)
    parser.add_argument("--analysis-dir", type=Path, default=ANALYSIS_DIR)
    parser.add_argument("--public-dir", type=Path, default=PUBLIC_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--min-count", type=int, default=20)
    parser.add_argument("--min-authors", type=int, default=15)
    parser.add_argument("--min-nodes", type=int, default=3)
    parser.add_argument("--limit", type=int, default=300)
    parser.add_argument("--skip-cache-sync", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    index_path = args.public_dir / "dynamic-content-hotspots-index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    token_cache = args.analysis_dir / "content_tokens.sqlite"
    cache_summary = None
    if not args.skip_cache_sync:
        cache_summary = sync_title_token_cache(
            args.source_db, args.analysis_dir, MIN_VALID_CREATE_AT, token_cache
        )
    coverage = {}
    review = {}
    _, families = content_family_config(args.analysis_dir)
    grouped = {term for group in index["content_groups"] for term in group["terms"]}
    grouped.update(child for child, parent in families.items() if parent in grouped)
    rows = collect_candidates(
        args.source_db,
        token_cache,
        set(index.get("terms", {})),
        _confirmed_detail_terms(args.analysis_dir),
        index["metadata"]["default_end_period"],
        args.min_count,
        args.min_authors,
        args.min_nodes,
        args.limit,
        coverage,
        member_families=families,
        aliases={term: item.get("aliases", []) for term, item in index["terms"].items()},
        grouped_terms=grouped,
        review=review,
    )
    previous_terms = set()
    if args.output.exists():
        try:
            previous_payload = json.loads(args.output.read_text(encoding="utf-8"))
            previous_terms = {
                item["term"] for item in previous_payload.get("candidates", [])
            }
        except (json.JSONDecodeError, KeyError, TypeError):
            previous_terms = set()
    current_terms = {item["term"] for item in rows}
    payload = {
        "metadata": {
            "default_end_period": index["metadata"]["default_end_period"],
            "min_count": args.min_count,
            "min_authors": args.min_authors,
            "min_nodes": args.min_nodes,
            "method": (
                "Candidates are production-tokenizer terms absent from the detail index. "
                "Frequency is only an eligibility floor; normalized recent change, active periods, "
                "author/node concentration, overlap with an indexed term, and title examples support "
                "a separate human decision about analytical value. The audit never modifies rules."
            ),
            "cache": cache_summary,
            "coverage": coverage,
        },
        "review": review,
        "changes": {
            "added": sorted(current_terms - previous_terms),
            "removed": sorted(previous_terms - current_terms),
        },
        "candidates": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp_path = args.output.with_suffix(f"{args.output.suffix}.tmp")
    temp_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temp_path.replace(args.output)
    print(f"Wrote {len(rows)} candidates to {args.output}")


if __name__ == "__main__":
    main()
