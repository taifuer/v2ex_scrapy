export function shiftMonth(period: string, offset: number) {
  if (!period) return ""
  const [year, month] = period.split("-").map(Number)
  const index = year * 12 + month - 1 + offset
  return `${Math.floor(index / 12)}-${String(index % 12 + 1).padStart(2, "0")}`
}

export function previousWindow<T extends { period: string }>(all: T[], selected: T[]) {
  if (!selected.length) return []
  const end = all.findIndex(row => row.period === selected[0].period)
  const n = selected.length
  if (end < n || all[end - n].period !== shiftMonth(selected[n - 1].period, 1 - 2 * n)) return []
  return all.slice(end - n, end)
}

export function periodDelta(current: number, previous?: number) {
  return previous ? (current - previous) / previous * 100 : null
}

export function hasComparison(totals: Record<string, number>, end: string) {
  return !!end && Array.from({ length: 24 }, (_, i) => shiftMonth(end, -i))
    .every(month => totals[month] > 0)
}

export function momentumRankings(
  rows: Iterable<[string, string, number]>,
  totals: Record<string, number>,
  end: string,
) {
  if (!hasComparison(totals, end)) return { rising: [], falling: [] }
  const start = shiftMonth(end, -11)
  const before = shiftMonth(end, -23)
  const sizes = [0, 0]
  for (const [month, total] of Object.entries(totals)) {
    if (month >= before && month <= end) sizes[month < start ? 0 : 1] += total
  }
  const buckets = new Map<string, number[]>()
  for (const [month, key, count] of rows) {
    if (month < before || month > end) continue
    const pair = buckets.get(key) || [0, 0]
    pair[month < start ? 0 : 1] += count
    buckets.set(key, pair)
  }
  const values = [...buckets].map(([key, [prev, now]]) => ({
    key, prev, now, delta: (now / sizes[1] - prev / sizes[0]) * 100,
  }))
  // Require support on the high side, so a disappearing topic can still rank.
  return {
    rising: values.filter(v => v.now >= 20 && v.delta >= 0.005)
      .sort((a, b) => b.delta - a.delta || b.now - a.now).slice(0, 20),
    falling: values.filter(v => v.prev >= 20 && v.delta <= -0.005)
      .sort((a, b) => a.delta - b.delta || b.prev - a.prev).slice(0, 20),
  }
}

export function yearWindows(available: string[], from: string, to: string) {
  const byYear = new Map<string, string[]>()
  for (const month of available) {
    const year = month.slice(0, 4)
    if (!byYear.has(year)) byYear.set(year, [])
    byYear.get(year)!.push(month)
  }
  return [...byYear].flatMap(([year, months]) => {
    const selected = months.filter(m => m >= from && m <= to)
    if (!selected.length) return []
    const start = selected[0]
    const end = selected[selected.length - 1]
    return [{ year, start, end, key: start + ":" + end, partial: selected.length !== months.length }]
  })
}
