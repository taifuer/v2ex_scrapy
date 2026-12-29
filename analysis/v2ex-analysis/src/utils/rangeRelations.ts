import { shiftMonth } from "./periodAnalysis"

export type History = {
  labels: string[][]
  rows: [string, number[], number[], number[], number[]][]
}
type Ranking = [string, number][]

function accumulate(values: number[], counts: Map<number, number>) {
  for (let i = 0; i < values.length; i += 2) {
    const key = values[i]
    counts.set(key, (counts.get(key) || 0) + values[i + 1])
  }
}

function rank(counts: Map<number, number>, labels: string[], minimum = 1): Ranking {
  return Array.from(counts, ([id, count]): [string, number] => [labels[id], count])
    .filter(([, count]) => count >= minimum)
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "zh-CN"))
    .slice(0, 20)
}

export function summarizeRelations(data: History, start: string, end: string) {
  const counts = data.labels.map(() => new Map<number, number>())
  for (const [period, ...groups] of data.rows) {
    if (period < start || period > end) continue
    groups.forEach((pairs, i) => accumulate(pairs, counts[i]))
  }
  const [topics, terms, nodes, authors] = counts.map((map, i) => rank(map, data.labels[i], i === 3 ? 2 : 1))
  return { topics, terms, nodes, authors, total: [...counts[2].values()].reduce((a, b) => a + b, 0) }
}

export function nodeChange(data: History, start: string, end: string, yearly: boolean) {
  if (!end || start >= end) return
  const since = yearly ? end.slice(0, 4) + "-01" : end
  const before = shiftMonth(since, yearly ? -12 : -1)
  const until = shiftMonth(end, yearly ? -12 : -1)
  if (before < start) return
  const now = new Map<number, number>()
  const prior = new Map<number, number>()
  for (const [period, , , nodes] of data.rows) {
    if (period >= since && period <= end) accumulate(nodes, now)
    if (period >= before && period <= until) accumulate(nodes, prior)
  }
  const items = Array.from(new Set([...now.keys(), ...prior.keys()]), id => {
    const current = now.get(id) || 0
    const previous = prior.get(id) || 0
    return { node: data.labels[2][id], current, previous, delta: current - previous }
  })
  const current = items.reduce((sum, item) => sum + item.current, 0)
  const previous = items.reduce((sum, item) => sum + item.previous, 0)
  const changes = items.filter(item => item.delta !== 0)
    .sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta) || b.current - a.current)
  if (current + previous < 20 || !changes.length) return
  const leaders = changes.slice(0, 3)
  if (items.length > leaders.length) {
    const restCurrent = current - leaders.reduce((sum, item) => sum + item.current, 0)
    const restPrevious = previous - leaders.reduce((sum, item) => sum + item.previous, 0)
    leaders.push({ node: "", current: restCurrent, previous: restPrevious, delta: restCurrent - restPrevious })
  }
  const month = Number(end.slice(5))
  const coverage = month === 12 ? "" : month === 1 ? " 1 月" : ` 1 至 ${month} 月`
  return {
    items: leaders, previous, current,
    label: yearly ? `${end.slice(0, 4)} 年${coverage}较上年同期` : `${until} 至 ${end}`,
    period: yearly ? end.slice(0, 4) : end,
  }
}

export type ChangeSummary = NonNullable<ReturnType<typeof nodeChange>>
