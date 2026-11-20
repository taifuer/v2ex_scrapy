import type { DashboardChart } from "../chartRuntime"
import { chartTheme, comparisonDashes, comparisonSymbols } from "../chartTheme"
import { clearLegendHoverAfterSelection, responsiveChartSides, wrappedLegendLayout } from "./chartLayout"
import { chartTooltip } from "./chartTooltip"
import { formatNumber, formatPostShare } from "./format"

export type TrendMetric = "count" | "share"
type DetailLine = {
  name: string
  color: string
  points: { count: number; contentRank?: number }[]
}

export function renderDetailTrend(chart: DashboardChart, totals: Map<string, number>, lines: DetailLine[], options: {
  metric: TrendMetric
  from: string
  to: string
  selectedPeriod: string
  selectablePeriods: string[]
  select: (period: string) => void
}) {
  const element = chart.getDom()
  const periods = [...totals.keys()]
  const denominators = [...totals.values()]
  const shares = lines.map(line => line.points.map(({ count }, i) =>
    denominators[i] > 0 ? count / denominators[i] * 100 : null))
  const byShare = options.metric === "share"
  const selectable = new Set(options.selectablePeriods)
  const legend = lines.length > 1 ? wrappedLegendLayout(element, lines.map(line => line.name)) : null
  const previous = legend ? chart.getOption() as { series?: { name: string }[]; legend?: { selected?: Record<string, boolean> }[] } | undefined : undefined
  const selected = previous?.series?.[0]?.name === lines[0].name ? previous?.legend?.[0]?.selected : undefined
  if (!legend) element.style.height = "300px"
  element.dataset.selectedPeriod = options.selectedPeriod
  chart.resize()
  chart.setOption({
    aria: { enabled: true }, animation: false,
    color: lines.map(line => line.color),
    tooltip: {
      trigger: "axis", confine: true, enterable: true,
      formatter(items: { seriesIndex: number; dataIndex: number; marker: string }[]) {
        if (!items.length) return ""
        const i = items[0].dataIndex
        const sorted = [...items].sort((a, b) => lines[b.seriesIndex].points[i].count - lines[a.seriesIndex].points[i].count)
        const period = periods[i]
        const firstMonth = options.from.startsWith(period) ? Number(options.from.slice(5)) : 1
        const lastMonth = options.to.startsWith(period) ? Number(options.to.slice(5)) : 12
        const label = period.length === 4 && (firstMonth !== 1 || lastMonth !== 12)
          ? `${period}（${firstMonth === lastMonth ? firstMonth : `${firstMonth}–${lastMonth}`} 月）` : period
        return chartTooltip(`${label} · 基数 ${formatNumber(denominators[i])} 帖`, sorted.map(({ seriesIndex, marker }) => {
          const { name, points } = lines[seriesIndex]
          const { count, contentRank } = points[i]
          const countLabel = `${formatNumber(count)} 帖`
          const shareLabel = formatPostShare(shares[seriesIndex][i])
          const rank = contentRank ? ` · #${formatNumber(contentRank)}` : ""
          return { name, marker, value: byShare ? shareLabel : countLabel, detail: (byShare ? countLabel : shareLabel) + rank }
        }), 1)
      },
    },
    legend: legend ? { ...legend.option, selected } : { show: false },
    grid: { top: 28, ...responsiveChartSides(element), bottom: legend?.gridBottom || 48 },
    xAxis: {
      type: "category", boundaryGap: false, data: periods,
      axisLabel: { color: chartTheme.axis, fontSize: 11, hideOverlap: true, showMinLabel: true, showMaxLabel: true },
      axisLine: { lineStyle: { color: chartTheme.axisLine } },
    },
    yAxis: {
      type: "value", name: byShare ? "帖子占比" : "帖子数", min: 0, minInterval: byShare ? undefined : 1,
      nameTextStyle: { color: chartTheme.axis, fontSize: 12 },
      axisLabel: { color: chartTheme.axis, fontSize: 11, formatter: byShare ? "{value}%" : undefined },
      splitLine: { lineStyle: { color: chartTheme.gridLine } },
    },
    series: lines.map(({ name, points, color }, k) => ({
      name, type: "line", showSymbol: k === 0 || periods.length <= 24,
      symbol: comparisonSymbols[k], symbolSize: 6, cursor: k === 0 ? "pointer" : "default",
      data: points.map(({ count }, i) => {
        const value = byShare ? shares[k][i] : count
        if (k !== 0) return value
        const active = options.selectedPeriod === periods[i]
        const fill = active ? color : "#fff"
        return {
          value, symbolSize: count > 0 && selectable.has(periods[i]) ? (active ? 9 : 5) : 0,
          itemStyle: { color: fill, borderColor: color, borderWidth: active ? 2 : 1.5 },
          emphasis: { scale: 1.3, itemStyle: { color: fill, borderColor: color, borderWidth: 2 } },
        }
      }),
      lineStyle: { width: k === 0 ? 3 : 2.2, color, type: comparisonDashes[k] },
      itemStyle: { color },
      areaStyle: lines.length === 1 ? { color: "rgba(217,72,65,.08)" } : undefined,
      emphasis: { focus: "series", lineStyle: { width: k === 0 ? 4 : 3.5 } },
    })),
  } as any, true)
  clearLegendHoverAfterSelection(chart)
  chart.off("click")
  chart.on("click", (params: any) => {
    if (params.componentType === "series" && params.seriesName === lines[0].name && selectable.has(params.name)) {
      options.select(options.selectedPeriod === params.name ? "" : params.name)
    }
  })
}
