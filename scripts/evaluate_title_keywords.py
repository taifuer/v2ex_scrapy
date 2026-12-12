#!/usr/bin/env python3
import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis.content_hotspots import (  # noqa: E402
    TitleTokenizer,
    content_family_config,
    expand_content_families,
    normalize_title_text,
)


ANALYSIS_DIR = ROOT / "analysis"
DEFAULT_GOLD = ANALYSIS_DIR / "title_keyword_gold.jsonl"


def title_key(title: str) -> str:
    return " ".join(normalize_title_text(title).casefold().split())


def check_blind_titles(rows: list[dict], gold_path: Path) -> None:
    known_titles = {
        title_key(row["title"])
        for path in (gold_path, ROOT / "tests/title_keyword_boundaries.jsonl")
        for row in load_gold(path)
    }
    if len({title_key(row["title"]) for row in rows}) != len(rows):
        raise ValueError("Holdout contains duplicate titles")
    for row in rows:
        if row.get("review_kind") != "holdout" or row.get("suggested") is not None:
            raise ValueError("Only blind holdout rows without suggested terms are allowed")
        if title_key(row["title"]) in known_titles:
            raise ValueError("Holdout overlaps with the regression gold set")


def load_holdout(path: Path, gold_path: Path) -> list[dict]:
    rows = load_gold(path, approved_holdout=True)
    check_blind_titles(rows, gold_path)
    return rows


def rule_fingerprint(analysis_dir: Path) -> str:
    digest = hashlib.sha256()
    for name in (
        "content_detail_terms.txt", "content_low_volume_terms.txt", "content_families.json",
        "content_index_only_terms.txt",
        "content_groups.json", "content_stopwords.txt", "content_synonyms.json", "content_user_dict.txt",
    ):
        path = analysis_dir / name
        digest.update(name.encode())
        digest.update(path.read_bytes())
    digest.update((ROOT / "analysis/content_hotspots.py").read_bytes())
    return digest.hexdigest()


def load_gold(path: Path, *, approved_holdout: bool = False) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as fp:
        for line_number, raw_line in enumerate(fp, 1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            row = json.loads(line)
            if approved_holdout and (row.get("review_status") != "approved" or not isinstance(row.get("expected"), list)):
                raise ValueError(f"Holdout needs an independent approved full annotation at {path}:{line_number}")
            if not isinstance(row.get("title"), str):
                raise ValueError(f"invalid gold row at {path}:{line_number}")
            has_expected = isinstance(row.get("expected"), list)
            has_constraints = isinstance(row.get("required"), list) or isinstance(
                row.get("forbidden"), list
            )
            if has_expected == has_constraints:
                raise ValueError(
                    f"gold row must define expected or required/forbidden at {path}:{line_number}"
                )
            for field in ("expected", "required", "forbidden"):
                if field not in row:
                    continue
                values = [str(term) for term in row.get(field, [])]
                if len(values) != len(set(values)):
                    raise ValueError(
                        f"duplicate {field} term at {path}:{line_number}"
                    )
                row[field] = values
            row.setdefault("id", f"line-{line_number}")
            row.setdefault("category", "uncategorized")
            rows.append(row)
    if not rows:
        raise ValueError(f"gold dataset is empty: {path}")
    return rows


def sample_fingerprint(rows: list[dict]) -> str:
    # The sampling rules can change between runs. Pin the actual blind inputs.
    records = sorted((row["topic_id"], row["title"], row["stratum"]) for row in rows)
    return hashlib.sha256(json.dumps(records, ensure_ascii=False).encode()).hexdigest()


def dashboard_review_rows(sample: list[dict], annotations: dict, terms: set[str], gold: Path) -> list[dict]:
    check_blind_titles(sample, gold)
    if annotations.get("scope") != "dashboard_model_review" or not sample:
        raise ValueError("A separate model review of a non-empty dashboard sample is required")
    if annotations.get("sample_sha256") != sample_fingerprint(sample):
        raise ValueError("The blind sample differs from the labeled titles")
    labels = annotations["labels"]
    if len(sample) != len(labels) or set(labels) != {str(row["topic_id"]) for row in sample}:
        raise ValueError("Expected one annotation per sampled post")
    rows = []
    for row in sample:
        topic_id = str(row["topic_id"])
        expected = labels[topic_id]
        if (
            not isinstance(expected, list)
            or not all(isinstance(t, str) for t in expected)
            or len(set(expected)) != len(expected)
            or set(expected) - terms
        ):
            raise ValueError(f"Invalid, duplicate or unindexed labels for post {topic_id}: {expected}")
        rows.append({"id": topic_id, "category": row["stratum"], "title": row["title"], "expected": expected})
    return rows


def evaluate(
    rows: list[dict], tokenizer: TitleTokenizer, *,
    terms: set[str] | None = None, member_families: dict[str, str] | None = None,
) -> dict:
    true_positive = false_positive = false_negative = exact = exact_rows = 0
    constraint_rows = constraint_passes = 0
    categories: dict[str, Counter] = {}
    differences = []
    for row in rows:
        actual = tokenizer.tokenize(row["title"])
        if terms is not None:
            actual = expand_content_families(actual, member_families or {}) & terms
        expected = set(row.get("expected", []))
        required = set(row.get("required", []))
        forbidden = set(row.get("forbidden", []))
        if "expected" in row:
            tp = len(expected & actual)
            fp = len(actual - expected)
            fn = len(expected - actual)
            true_positive += tp
            false_positive += fp
            false_negative += fn
            is_exact = actual == expected
            exact += int(is_exact)
            exact_rows += 1
            missing = expected - actual
            unexpected = actual - expected
        else:
            tp = fp = fn = 0
            constraint_rows += 1
            missing = required - actual
            unexpected = forbidden & actual
            is_exact = not missing and not unexpected
            constraint_passes += int(is_exact)
        category = categories.setdefault(row["category"], Counter())
        category.update({"rows": 1, "exact": int(is_exact), "tp": tp, "fp": fp, "fn": fn})
        if not is_exact:
            differences.append(
                {
                    "id": row["id"],
                    "category": row["category"],
                    "title": row["title"],
                    "missing": sorted(missing),
                    "unexpected": sorted(unexpected),
                }
            )

    precision = true_positive / max(1, true_positive + false_positive)
    recall = true_positive / max(1, true_positive + false_negative)
    f1 = 2 * precision * recall / max(1e-12, precision + recall)
    return {
        "rows": len(rows),
        "exact_labeled_rows": exact_rows,
        "exact_rows": exact,
        "true_positives": true_positive,
        "false_positives": false_positive,
        "false_negatives": false_negative,
        "exact_rate": round(exact / exact_rows, 4) if exact_rows else None,
        "constraint_rows": constraint_rows,
        "constraint_pass_rate": round(constraint_passes / constraint_rows, 4) if constraint_rows else None,
        "precision": round(precision, 4) if exact_rows else None,
        "recall": round(recall, 4) if exact_rows else None,
        "f1": round(f1, 4) if exact_rows else None,
        "categories": {
            name: {
                "rows": values["rows"],
                "exact_rate": round(values["exact"] / values["rows"], 4),
            }
            for name, values in sorted(categories.items())
        },
        "differences": differences,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate production title keywords against a reviewed JSONL corpus"
    )
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--analysis-dir", type=Path, default=ANALYSIS_DIR)
    parser.add_argument("--output", type=Path)
    review = parser.add_mutually_exclusive_group()
    review.add_argument("--holdout-review", type=Path)
    review.add_argument("--dashboard-audit", type=Path, help="Blind JSONL sample for a model-only dashboard audit")
    parser.add_argument("--model-labels", type=Path, help="Separate dashboard labels keyed by post ID")
    parser.add_argument("--min-precision", type=float, default=0.97)
    parser.add_argument("--min-recall", type=float, default=0.95)
    parser.add_argument("--min-exact-rate", type=float, default=0.90)
    parser.add_argument("--min-constraint-pass-rate", type=float, default=1.0)
    args = parser.parse_args()
    if bool(args.dashboard_audit) != bool(args.model_labels):
        parser.error("--dashboard-audit and --model-labels must be supplied together")
    return args


def main() -> None:
    args = parse_args()
    dataset = args.dashboard_audit or args.holdout_review or args.gold
    tokenizer = TitleTokenizer(args.analysis_dir)
    if args.dashboard_audit:
        index_path = args.analysis_dir / "v2ex-analysis/public/dynamic-content-hotspots-index.json"
        terms = set(json.loads(index_path.read_text(encoding="utf-8"))["terms"])
        sample = [json.loads(line) for line in dataset.read_text(encoding="utf-8").splitlines() if line.strip()]
        labels = args.model_labels.read_bytes()
        rows = dashboard_review_rows(sample, json.loads(labels), terms, args.gold)
        _, families = content_family_config(args.analysis_dir)
        report = evaluate(rows, tokenizer, terms=terms, member_families=families)
        report.update(
            evaluation_scope="dashboard_model_review",
            labels_sha256=hashlib.sha256(labels).hexdigest(),
            vocabulary_sha256=hashlib.sha256(json.dumps(sorted(terms)).encode()).hexdigest(),
        )
    else:
        rows = load_holdout(dataset, args.gold) if args.holdout_review else load_gold(dataset)
        report = evaluate(rows, tokenizer)
        report["evaluation_scope"] = "reviewed_holdout" if args.holdout_review else "targeted_regression"
    report["dataset_sha256"] = hashlib.sha256(dataset.read_bytes()).hexdigest()
    report["rules_sha256"] = rule_fingerprint(args.analysis_dir)
    report["interpretation"] = "Results apply only to this labeled sample, not overall corpus accuracy."
    encoded = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temp_path = args.output.with_suffix(f"{args.output.suffix}.tmp")
        temp_path.write_text(encoded + "\n", encoding="utf-8")
        temp_path.replace(args.output)
    print(encoded)
    if any(report[key] is not None and report[key] < minimum for key, minimum in (
        ("precision", args.min_precision), ("recall", args.min_recall),
        ("exact_rate", args.min_exact_rate), ("constraint_pass_rate", args.min_constraint_pass_rate),
    )):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
