<script setup lang="ts">
import type { ChangeSummary } from "../utils/rangeRelations"
import { ArrowDownRight, ArrowUpRight } from "@lucide/vue"

defineProps<{ change: ChangeSummary; nodeLabel: (node: string) => string; canSelect: boolean }>()
defineEmits<{ select: [period: string] }>()
const number = (value: number) => value.toLocaleString("zh-CN")
const signed = (value: number) => (value > 0 ? "+" : "") + number(value)
</script>

<template>
  <section class="change-sources">
    <header>
      <h3>变化来源</h3>
      <span>{{ change.label }}，{{ number(change.previous) }} → {{ number(change.current) }} 帖（{{ signed(change.current - change.previous) }}）</span>
      <button v-if="canSelect" type="button" @click="$emit('select', change.period)">查看当期代表帖子</button>
    </header>
    <ul>
      <li v-for="item in change.items" :key="item.node">
        <strong>{{ item.node ? nodeLabel(item.node).split(" · ")[0] : "其他节点" }}</strong>
        <span>{{ number(item.previous) }} → {{ number(item.current) }}</span>
        <b :class="{ up: item.delta > 0, down: item.delta < 0 }">
          <component v-if="item.delta" :is="item.delta > 0 ? ArrowUpRight : ArrowDownRight" :size="15" aria-hidden="true" />
          {{ signed(item.delta) }} 帖
        </b>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.change-sources { padding: 14px 0 12px; border-top: 1px solid var(--line); color: var(--muted); font-size: var(--font-label); font-variant-numeric: tabular-nums; }
.change-sources header, .change-sources li { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; }
.change-sources h3 { margin: 0; color: var(--ink); font-size: 15px; }
.change-sources button { margin-left: auto; color: var(--accent); font: inherit; border: 0; background: transparent; padding: 5px 0; }
.change-sources button:hover { text-decoration: underline; }
.change-sources ul { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 275px), 1fr)); gap: 8px; margin: 10px 0 0; padding: 0; }
.change-sources li { background: var(--soft); border-radius: 6px; padding: 10px 12px; }
.change-sources strong { color: var(--text); margin-right: auto; overflow-wrap: anywhere; }
.change-sources b { display: inline-flex; align-items: center; gap: 3px; }
@media (min-width: 681px) and (max-width: 1250px) {
  .change-sources ul:has(li:nth-child(4)) { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 680px) {
  .change-sources header span { order: 1; flex-basis: 100%; }
  .change-sources li { padding: 8px; column-gap: 7px; }
}
</style>
