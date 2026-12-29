import { chartTooltip } from "./chartTooltip"
import { formatNumber, formatPostShare } from "./format"

export const weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

// The stored months are already Beijing calendar dates. UTC arithmetic keeps
// weekday counts independent of the reader's timezone and local DST.
export function weekdayCounts(periods: string[], through?: string) {
  const counts = Array(7).fill(0) as number[]
  for (const period of periods) {
    const [year, month] = period.split("-").map(Number)
    const first = (new Date(Date.UTC(year, month - 1, 1)).getUTCDay() + 6) % 7
    const days = through?.startsWith(period)
      ? Number(through.slice(8, 10))
      : new Date(Date.UTC(year, month, 0)).getUTCDate()
    for (let day = 0; day < days; day++) counts[(first + day) % 7]++
  }
  return counts
}

type ActivityRow = [period: string, weekday: number, hour: number, topics: number, comments: number]

export function activityGrid(
  rows: ActivityRow[], periods: string[], metric: "topics" | "comments", through?: string,
  allHours?: [number, number][],
) {
  const occurrences = weekdayCounts(periods, through)
  const totals = weekdays.map(() => 0)
  const topics = metric === "topics"
  const data = Array.from({ length: 168 }, (_, i) => [i % 24, Math.floor(i / 24), allHours?.[i][topics ? 0 : 1] ?? 0])
  const label = topics ? "发帖" : "评论"
  const unit = topics ? " 帖" : " 条"
  if (!allHours) {
    const selected = new Set(periods)
    for (const [period, weekday, hour, posts, comments] of rows) {
      if (selected.has(period)) data[weekday * 24 + hour][2] += topics ? posts : comments
    }
  }
  let total = 0
  for (const [, weekday, value] of data) {
    totals[weekday] += value
    total += value
  }

  function tooltip({ value: [hour, weekday, count] }: { value: number[] }) {
    const day = weekdays[weekday]
    const days = occurrences[weekday]
    const time = (h: number) => String(h).padStart(2, "0") + ":00"
    const share = (base: number) => formatPostShare(base ? count / base * 100 : null)
    const mean = days ? count / days : null
    return chartTooltip(day + " " + time(hour) + "–" + time(hour + 1), [
      { name: "累计" + label, value: formatNumber(count) + unit },
      { name: "时段均值（" + days + " 天）", value: mean === null ? "无样本" : (mean > 0 && mean < 0.1 ? "<0.1" : formatNumber(mean, 1)) + unit },
      { name: "占" + day + "总量", value: share(totals[weekday]) },
      { name: "占所选区间总量", value: share(total) },
    ], 1)
  }
  return { data, label, tooltip, maxValue: Math.max(1, ...data.map(row => row[2])) }
}
