import { initChart, type DashboardChart } from "./chartRuntime"
import { chartTheme, overviewLaneColors } from "./chartTheme"

export type PresentationChartSpec = {
  kind: "line" | "small_multiples" | "monthly_bars" | "hourly_bars" | "grouped_bar" | "horizontal_bar"
  categories: string[]
  series: { name: string; values: number[]; raw?: number[]; highlight?: { category: string; label: string } }[]
  axis_name?: string
  axis_max?: number
  unit?: string
  partial?: string[]
  annotations?: { category: string; label: string }[]
  category_kind?: string | null
  series_kind?: string | null
}

type ChartContext = { nodeLabel?: (node: string) => string }
export type PresentationChartHandle = { resize: () => void; dispose: () => void }

const palette = [chartTheme.primary, chartTheme.orange, chartTheme.teal, chartTheme.purple, "#bd466e", "#657482"]
const namedColors: Record<string, string> = {
  "新增成员": overviewLaneColors[0], "帖子": overviewLaneColors[1], "评论": overviewLaneColors[2],
  "前五年": "#91a7bf", "后五年": chartTheme.primary, "jobs": chartTheme.purple, "create": chartTheme.teal,
  "AI": chartTheme.coral, "ChatGPT": chartTheme.orange, "GPT": "#c45a1d", "模型": chartTheme.purple,
  "DeepSeek": chartTheme.teal, "Cursor": "#b2762d", "Claude Code": chartTheme.purple,
  "Claude": "#245cc1", "Gemini": "#8743b3", "Kimi": "#bd3c68", "Qwen": chartTheme.axis, "GLM": "#968015",
  "Agent": chartTheme.primary, "大模型": "#bd5b28", "Codex": chartTheme.primary, "Python": chartTheme.primary, "Java": chartTheme.orange,
  "黄金": "#aa630c", "A股": chartTheme.coral, "美股": chartTheme.primary, "基金": chartTheme.teal,
  "招聘": chartTheme.teal, "面试": chartTheme.primary, "裁员": chartTheme.coral, "失业": chartTheme.purple,
  "投资与经济": chartTheme.primary, "加密与 Web3": chartTheme.orange,
  "买房": chartTheme.primary, "房价": chartTheme.orange, "房贷": chartTheme.purple, "租房": chartTheme.teal,
  "拼车": "#0891a0", "订阅": chartTheme.purple, "88vip": "#b2762d",
}

function seriesColors(spec: PresentationChartSpec) {
  if (spec.series.length === 1) return [chartTheme.primary]
  const used = new Set<string>()
  return spec.series.map((item, index) => {
    const preferred = namedColors[item.name] || palette[index % palette.length]
    const color = used.has(preferred) ? palette.find(value => !used.has(value)) || preferred : preferred
    used.add(color)
    return color
  })
}

function escapeHtml(value: unknown) {
  return String(value ?? "").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]!))
}

function formatNumber(value: number, digits = 0) {
  return Number(value).toLocaleString("zh-CN", { maximumFractionDigits: digits })
}

function shortNumber(value: number) {
  return Math.abs(value) >= 10_000 ? `${formatNumber(value / 10_000, 1)}万` : formatNumber(value, 1)
}

function displayValue(value: number, unit = "") {
  if (unit === "%") return `${formatNumber(value, 2)}%`
  if (unit === "帖/万帖" || unit === "指数") return formatNumber(value, 1)
  return formatNumber(value)
}

function displayLabel(value: string, kind: string | null | undefined, context: ChartContext) {
  return kind === "node" ? (context.nodeLabel?.(value) || value).split(" · ")[0] : value
}

function categoryAxis(data: string[], width: number, boundaryGap = false, fontSize = 12) {
  const step = Math.max(1, Math.ceil((data.length - 1) / Math.max(2, Math.floor(width / 110))))
  return {
    type: "category", boundaryGap, data,
    axisLine: { lineStyle: { color: chartTheme.axisLine } },
    axisTick: { show: false },
    axisLabel: {
      color: chartTheme.axis, fontSize, margin: 14, showMinLabel: true, showMaxLabel: true,
      interval: (index: number) => index === 0 || index === data.length - 1 || (index % step === 0 && index < data.length - 1 - Math.ceil(step / 2)),
      formatter: (value: string) => /^\d{2}:00$/.test(value) ? `${Number(value.slice(0, 2))}时` : value,
    },
  }
}

function valueAxis(name: string, unit = "", fontSize = 12) {
  return {
    type: "value", name, nameLocation: "end", nameGap: 18,
    nameTextStyle: { align: "left", color: chartTheme.axis, fontSize, padding: [0, 0, 0, -6] },
    min: 0, splitNumber: 4,
    axisLabel: { color: chartTheme.axis, fontSize, formatter: (value: number) => unit === "%" ? `${value}%` : shortNumber(value) },
    splitLine: { lineStyle: { color: chartTheme.gridLine } },
  }
}

function legendHeight(names: string[], width: number, spacing = 46) {
  let rows = 1
  let used = 0
  for (const name of names) {
    const itemWidth = [...name].reduce((total, char) => total + (/[^\u0000-\u00ff]/.test(char) ? 12 : 7), 0) + spacing
    if (used && used + itemWidth > width) { rows += 1; used = 0 }
    used += itemWidth
  }
  return rows * 25
}

function tooltip(spec: PresentationChartSpec, context: ChartContext) {
  return (params: any[]) => {
    const items = [...params].sort((a, b) => Number(b.value) - Number(a.value))
    const category = displayLabel(String(items[0]?.axisValue ?? ""), spec.category_kind, context)
    const partial = spec.partial?.includes(category) ? " · 非完整年" : ""
    const rows = items.map(item => {
      const raw = spec.series[item.seriesIndex]?.raw?.[item.dataIndex]
      const value = displayValue(Number(item.value), spec.unit)
      const figure = raw == null ? value : formatNumber(raw) + "（" + value + "）"
      return `<div style="display:flex;align-items:center;gap:14px">${item.marker}<span style="flex:1">${escapeHtml(item.seriesName)}</span><strong>${figure}</strong></div>`
    })
    const heading = category + partial + (spec.unit === "指数" ? " · 数量（相对水平）" : "")
    return `<strong>${escapeHtml(heading)}</strong><div style="display:grid;gap:7px;margin-top:9px">${rows.join("")}</div>`
  }
}

function markLines(spec: PresentationChartSpec, compact: boolean) {
  const annotations = (spec.annotations || []).filter(item => spec.categories.includes(item.category))
  if (!annotations.length && spec.unit !== "指数") return undefined
  return {
    silent: true, symbol: ["none", "none"], z: 1,
    lineStyle: { color: chartTheme.pointer, type: "dashed", width: 1 },
    label: { color: chartTheme.axis, fontSize: 12, formatter: "{b}", position: "end", rotate: 0, distance: 8 },
    data: [
      ...annotations.map(item => ({
        name: item.label, xAxis: item.category,
        label: {
          show: !compact && !spec.partial?.includes(item.category),
          align: spec.categories.indexOf(item.category) < spec.categories.length * .25 ? "left" : "center",
        },
      })),
      ...(spec.unit === "指数" ? [{ yAxis: 100, label: { show: false } }] : []),
    ],
  }
}

function highlightedValues(spec: PresentationChartSpec, item: PresentationChartSpec["series"][number], color: string, showLabel = true) {
  return item.values.map((value, index) => spec.categories[index] === item.highlight?.category ? {
    value, symbol: "circle", symbolSize: 7,
    label: { show: showLabel, formatter: item.highlight.label, position: "top",
      align: index < item.values.length * .25 ? "left" : index >= item.values.length * .75 ? "right" : "center",
      color, fontSize: 12, backgroundColor: "#fff", padding: [4, 6], distance: 8 },
  } : spec.partial?.includes(spec.categories[index]) ? { value, symbol: "emptyCircle", symbolSize: 6 } : value)
}

function lineOptions(chart: DashboardChart, spec: PresentationChartSpec, context: ChartContext) {
  const width = chart.getWidth()
  const fontSize = width >= 1000 && chart.getHeight() >= 480 ? 14 : 12
  const compact = width < 600
  const names = spec.series.map(item => displayLabel(item.name, spec.series_kind, context))
  const colors = seriesColors(spec)
  const dense = width < 660 && names.length > 4
  const legend = names.length > 1 ? legendHeight(names, width - 16, dense ? 28 : 46) : 0
  const mobilePeaks = chart.getDom().parentElement?.querySelector<HTMLElement>(".deck-mobile-peaks")?.offsetHeight
  const reference = markLines(spec, compact || Boolean(mobilePeaks))
  return {
    color: colors,
    tooltip: { trigger: "axis", confine: true, formatter: tooltip(spec, context), textStyle: { fontSize: 13 } },
    legend: { show: names.length > 1, bottom: 0, left: "center", width: width - 8, type: "plain", itemWidth: dense ? 14 : 20, itemHeight: 3, itemGap: dense ? 9 : 18, textStyle: { color: chartTheme.text, fontSize }, selectedMode: true },
    grid: { left: compact ? 49 : 65, right: compact ? 24 : 32, top: 42, bottom: legend + 48 },
    xAxis: categoryAxis(spec.categories, width - (compact ? 100 : 150), false, fontSize),
    yAxis: valueAxis(mobilePeaks ? "" : spec.axis_name || "帖子数", spec.unit, fontSize),
    series: spec.series.map((item, index) => ({
      name: names[index], type: "line", data: highlightedValues(spec, item, colors[index]),
      showSymbol: Boolean(item.highlight || spec.partial?.length), symbol: "emptyCircle",
      symbolSize: (_value: number, params: any) => spec.partial?.includes(spec.categories[params.dataIndex]) ? 8 : 0,
      lineStyle: { color: colors[index], width: 2.7 }, itemStyle: { color: colors[index] },
      legendHoverLink: false,
      emphasis: { disabled: window.matchMedia("(pointer: coarse)").matches, focus: "series", lineStyle: { width: 3.5 } },
      markLine: index === 0 ? reference : undefined,
    })),
  }
}

function monthlyOptions(chart: DashboardChart, spec: PresentationChartSpec) {
  const width = chart.getWidth()
  const compact = width < 600
  const item = spec.series[0]
  const axis = categoryAxis(spec.categories, width - 80, true)
  const every = Math.max(1, Math.ceil(spec.categories.length / 12 / Math.max(2, Math.floor(width / 72))))
  const start = Number(spec.categories[0].slice(0, 4))
  const last = Number(spec.categories[spec.categories.length - 1].slice(0, 4))
  return {
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, confine: true, formatter: tooltip(spec, {}) },
    grid: { top: 46, left: compact ? 46 : 64, right: compact ? 20 : 30, bottom: 38 },
    xAxis: { ...axis, axisLabel: { ...axis.axisLabel,
      interval: (index: number, month: string) => {
        const year = Number(month.slice(0, 4))
        return !index || (month.endsWith("-01") && year > start && (year - start) % every === 0 && last - year >= every)
      },
      showMaxLabel: last !== start, formatter: (month: string) => month.slice(0, 4),
    } },
    yAxis: valueAxis(spec.axis_name || "发帖量"),
    series: [{ type: "bar", name: item.name, barWidth: compact ? "100%" : "78%",
      itemStyle: { color: chartTheme.primary }, emphasis: { itemStyle: { color: chartTheme.highlight } },
      data: item.values.map((value, i) => spec.categories[i] !== item.highlight?.category ? value : {
        value, itemStyle: { color: chartTheme.highlight },
        label: { show: true, position: "top", distance: 8, padding: [4, 6], backgroundColor: "#fff",
          fontWeight: 600, fontSize: compact ? 12 : 14, color: chartTheme.highlight, formatter: item.highlight.label,
          align: i < item.values.length * 0.3 ? "left" : i > item.values.length * 0.7 ? "right" : "center" },
      }),
    }],
  }
}

function smallMultipleOptions(chart: DashboardChart, spec: PresentationChartSpec) {
  const bars = spec.kind === "hourly_bars"
  const width = chart.getWidth()
  const fontSize = width >= 1000 && chart.getHeight() >= 480 ? 14 : 12
  const colors = seriesColors(spec)
  const height = chart.getHeight()
  const count = spec.series.length
  // Reserve a heading above every plot and a separate gutter below each zero tick.
  const heading = fontSize + 18
  const gutter = Math.min(38, Math.max(18, Math.round(height * .055)))
  const plotHeight = (height - fontSize - 20 - count * heading - (count - 1) * gutter) / count
  const step = plotHeight + heading + gutter
  const barMax = bars ? Math.ceil(Math.max(...spec.series.flatMap(row => row.values))) : undefined
  return {
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    tooltip: {
      trigger: "axis", confine: true,
      formatter: (params: any[]) => {
        const item = params[0]
        if (!item) return ""
        return `<strong>${escapeHtml(item.axisValue)}</strong><div style="margin-top:8px">${spec.series.map((series, index) => `<div style="display:flex;gap:24px;justify-content:space-between;margin:5px 0;color:${colors[index]}"><span>${escapeHtml(series.name)}</span><strong>${bars ? displayValue(series.values[item.dataIndex], "%") : formatNumber(series.values[item.dataIndex]) + "/月"}</strong></div>`).join("")}</div>`
      },
    },
    grid: spec.series.map((_, index) => ({
      left: width < 600 ? 46 : 70, right: width < 600 ? 20 : 28,
      top: heading + index * step, height: plotHeight,
    })),
    xAxis: spec.series.map((_, index) => ({ ...categoryAxis(spec.categories, width - 120, bars, fontSize), gridIndex: index, axisLabel: index === spec.series.length - 1 ? categoryAxis(spec.categories, width - 120, bars, fontSize).axisLabel : { show: false } })),
    yAxis: spec.series.map((item, index) => {
      const peak = !bars && item.highlight ? `   {peak|峰值 ${item.highlight.label}}` : ""
      const axis = valueAxis(bars ? item.name + "占比" : `月均${item.name}${peak}`, bars ? "%" : "", fontSize)
      return {
        ...axis,
        max: barMax, splitNumber: 2, gridIndex: index, nameGap: 13,
        nameTextStyle: {
          align: "left", fontSize, color: colors[index], fontWeight: 600,
          rich: { peak: { fontSize: 12, fontWeight: 400, color: chartTheme.axis } },
        },
        axisLabel: { ...axis.axisLabel, hideOverlap: true },
      }
    }),
    series: spec.series.map((item, index) => ({
      name: item.name, type: bars ? "bar" : "line", barMaxWidth: 26, xAxisIndex: index, yAxisIndex: index,
      data: bars ? item.values : highlightedValues(spec, item, colors[index], false), showSymbol: true, symbolSize: 0,
      lineStyle: { color: colors[index], width: 2.7 }, itemStyle: { color: colors[index] },
      areaStyle: { color: colors[index], opacity: .06 },
    })),
  }
}

function barOptions(chart: DashboardChart, spec: PresentationChartSpec, context: ChartContext) {
  const grouped = spec.kind === "grouped_bar"
  const threshold = spec.category_kind === "threshold"
  const city = spec.category_kind === "city"
  const keyword = spec.category_kind === "keyword"
  const width = chart.getWidth()
  const fontSize = (threshold || keyword ? width >= 600 && chart.getHeight() >= 220 : width >= 1000 && chart.getHeight() >= 480) ? 14 : 12
  const compact = width < 600
  const colors = seriesColors(spec)
  const categories = spec.categories.map(item => displayLabel(item, spec.category_kind, context))
  const labelWidth = keyword ? 70 : city ? 36 : threshold ? 92 : compact ? 98 : 142
  return {
    color: colors,
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, confine: true, formatter: tooltip(spec, context) },
    legend: { show: grouped, bottom: 0, left: "center", width: width - 8, itemWidth: 18, itemHeight: 6, itemGap: 18, textStyle: { fontSize }, selectedMode: false },
    grid: { left: labelWidth + 8, right: keyword ? 34 : compact ? 48 : 70, top: 14, bottom: grouped ? legendHeight(spec.series.map(item => item.name), width - 16) + 46 : 54 },
    xAxis: {
      ...valueAxis(spec.axis_name || "帖子数", spec.unit, fontSize),
      max: spec.axis_max, splitNumber: keyword ? 3 : compact ? 2 : 4,
      nameLocation: "middle", nameGap: 32, nameTextStyle: { align: "center", color: chartTheme.axis, fontSize },
    },
    yAxis: { type: "category", inverse: true, data: categories, axisLine: { show: false }, axisTick: { show: false }, axisLabel: { color: chartTheme.text, fontSize, width: labelWidth, overflow: "break", lineHeight: 18 } },
    series: spec.series.map((item, index) => ({
      name: item.name, type: "bar", barMaxWidth: grouped ? 16 : 28, barMinHeight: 3, barGap: "30%", data: item.values,
      itemStyle: {
        color: keyword ? ({ dataIndex }: { dataIndex: number }) => dataIndex === 0 ? chartTheme.primary : "#91a7bf"
          : grouped ? colors[index] : chartTheme.primary,
        borderRadius: [0, 3, 3, 0],
      },
      label: { show: true, position: "right", color: chartTheme.text, fontSize, formatter: (params: any) => displayValue(Number(params.value), spec.unit) },
      emphasis: { disabled: true },
    })),
  }
}

export function createPresentationChart(element: HTMLElement, spec: PresentationChartSpec, context: ChartContext = {}): PresentationChartHandle {
  const chart = initChart(element)
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches
  let dimensions = ""
  function render() {
    const option = spec.kind === "monthly_bars" ? monthlyOptions(chart, spec)
      : spec.kind === "small_multiples" || spec.kind === "hourly_bars" ? smallMultipleOptions(chart, spec)
      : spec.kind === "line" ? lineOptions(chart, spec, context) : barOptions(chart, spec, context)
    const selected = (chart.getOption()?.legend as any[])?.[0]?.selected
    chart.setOption({ animation: !reducedMotion, animationDuration: 240, animationDurationUpdate: 0, ...option } as any, true)
    if (selected) chart.setOption({ legend: { selected } })
    dimensions = `${chart.getWidth()}:${chart.getHeight()}`
  }
  render()
  return {
    resize() {
      chart.resize()
      if (`${chart.getWidth()}:${chart.getHeight()}` !== dimensions) render()
    },
    dispose() { chart.dispose() },
  }
}
