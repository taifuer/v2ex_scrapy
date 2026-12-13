<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef } from "vue"
import { trendTable, type TrendTable } from "../utils/trendTable"
import type { DashboardChart } from "../chartRuntime"
import type { TrendMetric } from "../utils/detailTrend"
import { formatPostShare } from "../utils/format"

const props = defineProps<{
  chartId: string
  periods: string[]
  selectedPeriod: string
  metric?: TrendMetric
}>()
const emit = defineEmits<{ select: [period: string] }>()
const open = ref(false)
const data = shallowRef<TrendTable>({ columns: [], rows: [] })
const colors = shallowRef<string[]>([])
const maximum = computed(() => props.metric && data.value.columns.length > 1
  ? Math.max(0, ...data.value.rows.flatMap(row => row.values.map(value => value ?? 0)))
  : 0)
let chart: DashboardChart | undefined
let element: HTMLElement | null = null
let request = 0

function refresh() {
  if (!chart || chart.isDisposed()) return
  const option = chart.getOption() as { color?: string[] }
  data.value = trendTable(option)
  colors.value = option?.color || []
}

function detach() {
  chart?.off("finished", refresh)
  chart = undefined
  element?.removeEventListener("dashboard-chart-ready", ready)
  element = null
}

function bind(instance: DashboardChart | undefined) {
  chart?.off("finished", refresh)
  chart = instance
  chart?.on("finished", refresh)
  refresh()
}

function ready(event: Event) {
  bind((event as CustomEvent<DashboardChart>).detail)
}

async function toggle(event: Event) {
  open.value = (event.currentTarget as HTMLDetailsElement).open
  const token = ++request
  detach()
  if (!open.value) return
  element = document.getElementById(props.chartId)
  element?.addEventListener("dashboard-chart-ready", ready)
  const { chartFor } = await import("../chartRuntime")
  if (token !== request) return
  bind(element ? chartFor(element) : undefined)
}

onBeforeUnmount(() => { request++; detach() })
</script>

<template>
  <details class="trend-data" @toggle="toggle">
    <summary>趋势数据</summary>
    <div v-if="open" class="trend-data-scroll" role="region" aria-label="趋势数据表" tabindex="0">
      <table :style="{ '--columns': data.columns.length }">
        <caption class="sr-only">当前图表的逐期数值，按时间倒序</caption>
        <thead><tr><th scope="col">时间</th><th v-for="column in data.columns" :key="column" scope="col">{{ column }}</th></tr></thead>
        <tbody>
          <tr v-for="row in data.rows" :key="row.period">
            <th scope="row">
              <button v-if="periods.includes(row.period)" class="text-action" :aria-pressed="selectedPeriod === row.period" :aria-label="`${row.period} 代表帖子`" @click="emit('select', selectedPeriod === row.period ? '' : row.period)">{{ row.period }}</button>
              <span v-else>{{ row.period }}</span>
            </th>
            <td v-for="(value, index) in row.values" :key="index">
              <div class="trend-value">
                <span v-if="maximum && value !== null" class="trend-bar" aria-hidden="true">
                  <i :style="{ width: (value / maximum * 100) + '%', background: colors[index] }"></i>
                </span>
                <span>{{ metric === 'share' ? formatPostShare(value) : value === null ? '未知' : value.toLocaleString('zh-CN', { maximumFractionDigits: 2 }) }}</span>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </details>
</template>

<style scoped>
.trend-data { margin-top: 8px; color: var(--muted); font-size: 13px; }
summary { width: fit-content; padding: 6px 0; cursor: pointer; }
.trend-data-scroll { max-height: 320px; overflow: auto; margin-top: 8px; border: 1px solid var(--line, #e4e7ec); border-radius: 4px; }
table { width: 100%; border-spacing: 0; font-variant-numeric: tabular-nums; }
th, td { padding: 9px 12px; text-align: right; border-bottom: 1px solid var(--line, #e4e7ec); white-space: nowrap; }
th:first-child { position: sticky; left: 0; width: 104px; text-align: left; }
thead th:not(:first-child) { width: calc((100% - 104px) / var(--columns)); }
thead th { position: sticky; top: 0; z-index: 1; background: #f8fafc; color: var(--ink); font-weight: 600; }
thead th:first-child { z-index: 2; }
tbody th { background: white; font-weight: 400; }
tbody tr:last-child > * { border-bottom: 0; }
tbody tr:hover, tbody tr:hover th { background: #f8fafc; }
.trend-value { display: flex; justify-content: flex-end; align-items: center; gap: 10px; }
.trend-bar { flex: 1; height: 6px; background: #f0f3f7; border-radius: 2px; }
.trend-bar + span { min-width: 4.5em; }
.trend-bar i { display: block; height: 100%; border-radius: inherit; opacity: .8; }
@media (max-width: 900px) {
  .trend-bar { display: none; }
  .trend-bar + span { min-width: 0; }
  td, th { padding-inline: 8px; }
}
button[aria-pressed="true"] { color: var(--accent); font-weight: 700; text-decoration: underline; }
summary:focus-visible, .trend-data-scroll:focus-visible, button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
</style>
