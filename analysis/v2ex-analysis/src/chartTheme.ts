export const chartTheme = {
  ink: "#17212f",
  text: "#34445a",
  axis: "#59697e",
  axisLine: "#d8e1ed",
  gridLine: "#edf1f6",
  pointer: "#91a5bf",
  primary: "#2563df",
  highlight: "#123873",
  secondary: "#8191a7",
  teal: "#087568",
  coral: "#ce4852",
  orange: "#c7651b",
  purple: "#8054b7",
}

export const overviewLaneColors = [chartTheme.teal, chartTheme.primary, chartTheme.coral] as const
export const engagementColors = [chartTheme.primary, chartTheme.coral, chartTheme.purple, chartTheme.teal] as const

export const categoricalColors = [
  chartTheme.primary, chartTheme.orange, chartTheme.coral, chartTheme.teal,
  chartTheme.purple, "#ad8212", "#338e57", "#d55e93",
  "#9c755f", "#6b7280", "#4e79a7", "#c2410c",
  "#7c3aed", "#33959d", "#be123c", "#4d7c0f",
  "#0891b2", "#a16207", "#4338ca", "#15803d",
  "#0369a1", "#b91c1c", "#6d28d9", "#047857", "#a21caf",
  "#ca8a04", "#1d4ed8", "#ea580c", "#0e7490", "#65a30d",
]

export const comparisonColors = [chartTheme.teal, chartTheme.orange, chartTheme.purple, chartTheme.coral]

export const comparisonSymbols = ["circle", "rect", "triangle", "diamond", "roundRect"]
export const comparisonDashes = ["solid", "dashed", "dotted", [8, 3, 2, 3], [12, 4]]

// Spread the low end: most ranked entries fall below 20% of the peak count.
export const heatmapColors = [
  "#f6f9fc", "#cee3f3", "#a5cce7", "#86b6db", "#6ba4d0", "#538fc2",
  "#377ab6", "#306ba3", "#285c90", "#204d7c", "#173e68",
]

export const heatmapEmphasis = {
  itemStyle: { color: chartTheme.ink, borderColor: "#fff", borderWidth: 1 },
  label: { color: "#fff", fontWeight: 700 },
}

export function heatmapText(value: number, maximum: number) {
  // At the 60% stop, both text colors have at least 4.5:1 contrast.
  return maximum > 0 && value >= maximum * 0.6 ? "#ffffff" : "#00040c"
}

export const dashboardFontFamily = 'Inter, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Microsoft YaHei", sans-serif'

export const heatmapSliderStyle = {
  borderColor: chartTheme.axisLine,
  backgroundColor: "#f6f8fb",
  fillerColor: "rgba(37, 99, 223, 0.12)",
  handleStyle: { color: "#fff", borderColor: chartTheme.axis },
  moveHandleStyle: { color: chartTheme.axis },
  selectedDataBackground: { lineStyle: { color: chartTheme.primary }, areaStyle: { color: "#b7cff8" } },
}
