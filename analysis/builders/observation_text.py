"""Direction-aware wording for descriptive comparisons, not causal claims."""


def change_text(current: float, previous: float) -> str:
    if previous <= 0:
        return "仍为零" if current == 0 else f"从零增至 {current:,g}"
    change = (current - previous) / previous * 100
    if abs(change) < 0.05:
        return "基本持平"
    direction = "增加" if change > 0 else "减少"
    return f"{direction} {abs(change):.1f}%"


def discussion_title(current_topics: float, previous_topics: float,
                     current_density: float, previous_density: float) -> str:
    if current_topics < previous_topics and current_density > previous_density:
        return "帖子减少，同期评论与发帖之比提高"
    if current_topics > previous_topics and current_density < previous_density:
        return "帖子增加，同期评论与发帖之比降低"
    return "前后五年的帖子与评论规模"
