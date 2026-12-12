export const overviewLaneColors = ["#0f766e", "#2563eb", "#d94841"] as const

export const categoricalColors = [
  "#4e79a7", "#f28e2b", "#e15759", "#76b7b2",
  "#59a14f", "#edc948", "#b07aa1", "#ff9da7",
  "#9c755f", "#6b7280", "#2563eb", "#c2410c",
  "#7c3aed", "#0f766e", "#be123c", "#4d7c0f",
  "#0891b2", "#a16207", "#4338ca", "#15803d",
  "#0369a1", "#b91c1c", "#6d28d9", "#047857", "#a21caf",
  "#ca8a04", "#1d4ed8", "#ea580c", "#0e7490", "#65a30d",
]

export const comparisonColors = ["#4e79a7", "#2f8f83", "#f28e2b", "#7c3aed"]

export const comparisonSymbols = ["circle", "rect", "triangle", "diamond", "roundRect"]
export const comparisonDashes = ["solid", "dashed", "dotted", [8, 3, 2, 3], [12, 4]]

export const heatmapColors = ["#f3f8f9", "#b4dfd8", "#218479", "#064d49"]

export function heatmapText(value: number, maximum: number) {
  return value >= maximum * 0.67 ? "#ffffff" : "#081c23"
}

export const dashboardFontFamily = 'Inter, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Microsoft YaHei", sans-serif'

export const chartTheme = {
  axis: "#5f6b7a",
  axisLine: "#d9dee7",
  gridLine: "#edf0f3",
  pointer: "#98a2b3",
  primary: "#2563eb",
  secondary: "#8a98a8",
  selected: "#d94841",
}
