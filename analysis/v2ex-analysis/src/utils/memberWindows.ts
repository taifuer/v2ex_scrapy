import type { MemberConcentrationRow, MemberEvolutionMetric } from "../types/analytics"
import type { yearWindows } from "./periodAnalysis"

type Leader = [string, number]
type WindowStats = [Leader[], number, number, number, number]
export type MemberWindows = Record<MemberEvolutionMetric, Record<string, WindowStats>>

export function memberYearData(
  source: { rank_rows: any[][]; concentration_rows: MemberConcentrationRow[] },
  windows: ReturnType<typeof yearWindows>,
  shards: Record<string, MemberWindows>,
  metric: MemberEvolutionMetric,
) {
  const ranks: any[][] = []
  const shares: MemberConcentrationRow[] = []
  for (const { year, key, start, end, partial } of windows) {
    if (partial && start !== end) {
      const shard = shards[year]
      if (!shard) continue
      const topics = shard.topics[key]
      const comments = shard.comments[key]
      if (!topics || !comments) continue
      shard[metric][key][0].forEach(([name, count], i) =>
        ranks.push(["year", year, metric, i + 1, name, count]))
      const [, t, t10, t50, t100] = topics
      const [, c, c10, c50, c100] = comments
      shares.push(["year", year, t, t10, t50, t100, c, c10, c50, c100])
    } else {
      const period = partial ? start : year
      for (const row of source.rank_rows) {
        if (row[1] === period && row[2] === metric) ranks.push(["year", year, ...row.slice(2)])
      }
      const values = source.concentration_rows.find(row => row[1] === period)
      if (values) shares.push(["year", year, values[2], values[3], values[4], values[5], values[6], values[7], values[8], values[9]])
    }
  }
  return { ranks, shares }
}
