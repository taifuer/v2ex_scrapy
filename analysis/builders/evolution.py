import hashlib
import json
from collections import defaultdict
from pathlib import Path


EVOLUTION_FORMAT_VERSION = 3
RANKING_LIMIT = 30


def topic_evolution_payload(payload: dict) -> dict:
    # Each year shard stores a tag once, followed by sparse (month, posts, replies) triples.
    series = {}
    for period, tag, posts, replies, *_ in payload.get("rows", []):
        series.setdefault(tag, []).extend((int(period[5:]), posts, replies))
    return {
        "by_tag": series,
        "stage_hotspots": payload.get("stage_hotspots", {"month": [], "year": []}),
    }


def content_evolution_payload(payload: dict, terms: dict) -> dict:
    return {
        "counts": [
            row[:3] for row in payload.get("rows", [])
            if terms.get(row[1], {}).get("ranked") is not False
        ],
        "rows": [row for row in payload.get("rows", []) if 0 < row[9] <= RANKING_LIMIT],
        "annual_rows": [
            row for row in payload.get("annual_rows", []) if 0 < row[9] <= RANKING_LIMIT
        ],
        "stage_hotspots": payload.get("stage_hotspots", {"month": [], "year": []}),
    }


def export_recent_heatmap(public_dir: Path, kind: str, shards: dict, write_json) -> dict | None:
    overview = public_dir / "dynamic-overview.json"
    if not overview.exists():
        return None
    periods = [item["period"] for item in json.loads(overview.read_text())["periods"][-60:]]
    if not periods:
        return None
    grouped = defaultdict(list)
    for year in sorted({p[:4] for p in periods}):
        if year not in shards:
            return None
        data = json.loads((public_dir / shards[year]).read_text())
        if kind == "topic":
            for tag, values in data["by_tag"].items():
                for i in range(0, len(values), 3):
                    month, posts, replies = values[i:i + 3]
                    period = f"{year}-{month:02d}"
                    grouped[period].append([period, tag, posts, replies])
        else:
            for row in data["rows"]:
                grouped[row[0]].append(row)
    rows = []
    active = set()
    for period in periods:
        items = grouped[period]
        if kind == "topic":
            active.update(row[1] for row in items if row[2])
            items.sort(key=lambda row: -row[2])
            # Keep ties at the cutoff: the browser uses zh-CN collation.
            if len(items) > RANKING_LIMIT:
                items = [row for row in items if row[2] >= items[RANKING_LIMIT - 1][2]]
        rows.extend(items)
    name = f"dynamic-{kind}-recent-heatmap.json"
    write_json(public_dir / name, {"rows": rows, "active": len(active)})
    return {"file": name, "start": periods[0], "end": periods[-1]}


def export_evolution_shards(public_dir: Path, write_json) -> None:
    """Derive browser payloads from aggregates, without reading the source database."""
    for kind, index_name, source_key in (
        ("topic", "dynamic-topics.json", "row_shards"),
        ("content", "dynamic-content-hotspots-index.json", "year_shards"),
    ):
        index_path = public_dir / index_name
        if not index_path.exists():
            continue
        index = json.loads(index_path.read_text(encoding="utf-8"))
        terms_fingerprint = hashlib.sha256(json.dumps(
            {term: entry.get("ranked") for term, entry in index.get("terms", {}).items()},
            sort_keys=True,
        ).encode("utf-8")).hexdigest()[:16]
        evolution_shards = {}
        group_shards = {}
        for year, name in index.get(source_key, {}).items():
            source = public_dir / name
            evolution_name = f"dynamic-{kind}-evolution-{year}.json"
            group_name = f"dynamic-{kind}-groups-{year}.json"
            evolution_shards[year] = evolution_name
            group_shards[year] = group_name
            outputs = [public_dir / evolution_name, public_dir / group_name]
            if (
                index.get("evolution_format") == EVOLUTION_FORMAT_VERSION
                and index.get("evolution_terms_fingerprint") == terms_fingerprint
                and all(path.exists() and path.stat().st_mtime_ns >= source.stat().st_mtime_ns for path in outputs)
            ):
                continue
            payload = json.loads(source.read_text(encoding="utf-8"))
            if kind == "content":
                evolution = content_evolution_payload(payload, index.get("terms", {}))
                groups = {key: payload.get(key, []) for key in ("group_rows", "group_term_rows")}
            else:
                evolution = topic_evolution_payload(payload)
                groups = {"group_topic_rows": payload.get("group_topic_rows", [])}
            write_json(outputs[0], evolution)
            write_json(outputs[1], groups)
        index.update(
            recent_heatmap=export_recent_heatmap(public_dir, kind, evolution_shards, write_json),
            evolution_format=EVOLUTION_FORMAT_VERSION,
            evolution_terms_fingerprint=terms_fingerprint,
            evolution_shards=evolution_shards,
            group_shards=group_shards,
        )
        write_json(index_path, index)
        expected = {*evolution_shards.values(), *group_shards.values()}
        for pattern in (f"dynamic-{kind}-evolution-*.json", f"dynamic-{kind}-groups-*.json"):
            for path in public_dir.glob(pattern):
                if path.name not in expected:
                    path.unlink()
