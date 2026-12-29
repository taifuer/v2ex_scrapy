"""Sparse monthly relations, loaded only for the primary detail selection."""

import hashlib
from collections import Counter, defaultdict


def ranked_relations(history: dict, periods: set[str], group: int) -> list[tuple[str, int]]:
    """Rank all labels after limiting monthly counts to a single reporting window."""
    labels = history["labels"][group]
    totals = Counter()
    for row in history["rows"]:
        if row[0] in periods:
            pairs = row[group + 1]
            for index, count in zip(pairs[::2], pairs[1::2]):
                totals[labels[index]] += count
    return sorted(totals.items(), key=lambda item: (-item[1], item[0].casefold(), item[0]))


class RelationHistory:
    def __init__(self, kind):
        self.kind = kind
        self.files = set()
        self.months = defaultdict(dict)

    def add(self, entity, period, topics, terms, node, author):
        by_month = self.months[entity]
        if period not in by_month:
            by_month[period] = [Counter() for _ in range(4)]
        topic_counts, term_counts, nodes, authors = by_month[period]
        topic_counts.update(topics)
        term_counts.update(terms)
        nodes[node] += 1
        if author:
            authors[author] += 1

    def export(self, entity, terms, author_counts, directory, write_json):
        # Keep month counts exact until after the range is selected. In particular,
        # summing monthly Top 20 lists would drop recurring low-volume labels.
        labels = [{} for _ in range(4)]
        rows = []
        for period, groups in sorted(self.months.pop(entity, {}).items()):
            row = [period]
            for i, counts in enumerate(groups):
                values = []
                for label, count in sorted(counts.items()):
                    if i == 1 and label not in terms:
                        continue
                    if i == 3 and author_counts[label] < 2:
                        continue
                    values.extend((labels[i].setdefault(label, len(labels[i])), count))
                row.append(values)
            rows.append(row)
        key = hashlib.blake2b(entity.encode(), digest_size=8).hexdigest()
        filename = f"dynamic-relations-{self.kind}-{key}.json"
        self.files.add(filename)
        write_json(directory / filename, {"labels": [list(d) for d in labels], "rows": rows})
        return filename
