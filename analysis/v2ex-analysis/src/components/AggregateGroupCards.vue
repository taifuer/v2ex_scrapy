<script setup lang="ts">
import { computed, ref } from "vue"
import { ChevronDown } from "@lucide/vue"
type AggregateItem = {
  key: string
  label: string
  count: number
  clickable?: boolean
  action?: string
  hint?: string
}

type AggregateCard = {
  id: string
  label: string
  description: string
  count: number
  share: number
  shareDelta: number | null
  coverage?: number
  items: AggregateItem[]
}

const props = withDefaults(defineProps<{
  cards: AggregateCard[]
  itemLabel: string
  emptyText?: string
}>(), {
  emptyText: "暂无符合展示条件的项目",
})

const emit = defineEmits<{
  select: [key: string, action?: string]
}>()
const mobileExpanded = ref(false)
const hiddenCardCount = computed(() => Math.max(0, props.cards.length - 4))

function formatNumber(value: number) {
  return new Intl.NumberFormat("zh-CN").format(Math.round(value || 0))
}
</script>

<template>
  <div class="aggregate-group-list" :class="{ 'mobile-expanded': mobileExpanded }">
    <article v-for="card in cards" :key="card.id" class="aggregate-group-card">
      <div class="aggregate-group-summary">
        <div class="aggregate-group-heading">
          <div class="aggregate-group-title">
            <h3>{{ card.label }}</h3>
            <span class="aggregate-group-total"><strong>{{ formatNumber(card.count) }}</strong> 帖</span>
          </div>
          <div class="aggregate-group-metrics" :class="{ 'with-coverage': card.coverage !== undefined }">
            <span title="占所选时间范围内全部帖子的比例">占比 <strong>{{ card.share.toFixed(2) }}%</strong></span>
            <span v-if="card.shareDelta !== null" title="最近 12 个月与此前 12 个月的帖子占比之差（百分点）">
              近 12 个月
              <strong v-if="Math.abs(card.shareDelta) < 0.005">0.00pp</strong>
              <strong v-else :class="card.shareDelta > 0 ? 'up' : 'down'">{{ card.shareDelta > 0 ? '+' : '' }}{{ card.shareDelta.toFixed(2) }}pp</strong>
            </span>
            <span v-else>近 12 个月 <strong>基期不足</strong></span>
            <span v-if="card.coverage !== undefined" title="至少命中一个原始话题的板块帖子占比">
              话题覆盖 <strong>{{ card.coverage.toFixed(1) }}%</strong>
            </span>
          </div>
        </div>
        <p>{{ card.description }}</p>
      </div>
      <div class="aggregate-group-items" role="group" :aria-label="card.label + ' · ' + itemLabel">
        <template v-for="item in card.items" :key="item.key">
          <button v-if="item.clickable !== false" type="button" :title="item.hint" @click="emit('select', item.key, item.action)">{{ item.label }} <small>{{ formatNumber(item.count) }}</small></button>
          <span v-else class="aggregate-group-static" :title="item.hint">{{ item.label }} <small>{{ formatNumber(item.count) }}</small></span>
        </template>
        <span v-if="!card.items.length" class="aggregate-group-empty">{{ emptyText }}</span>
      </div>
    </article>
    <button
      v-if="hiddenCardCount"
      type="button"
      class="aggregate-group-expand"
      :aria-expanded="mobileExpanded"
      @click="mobileExpanded = !mobileExpanded"
    >
      {{ mobileExpanded ? '收起板块' : `展开其余 ${hiddenCardCount} 个板块` }}
      <ChevronDown :size="16" :class="{ expanded: mobileExpanded }" aria-hidden="true" />
    </button>
  </div>
</template>

<style scoped>
.aggregate-group-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
.aggregate-group-card {
  display: grid;
  grid-row: span 2;
  grid-template-rows: subgrid;
  min-width: 0;
  padding: 14px 18px 14px 0;
  border-top: 1px solid var(--divider);
}
.aggregate-group-card:nth-child(even) { border-left: 1px solid var(--divider); padding-right: 0; padding-left: 18px; }
.aggregate-group-heading, .aggregate-group-title, .aggregate-group-metrics {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 4px 14px;
}
.aggregate-group-heading { color: var(--muted); font-size: var(--font-caption); font-variant-numeric: tabular-nums; }
.aggregate-group-title { gap: 4px 10px; }
.aggregate-group-title h3 { margin: 0; color: var(--ink); font-size: 15px; line-height: 1.45; }
.aggregate-group-total { border-left: 1px solid var(--line); padding-left: 10px; line-height: 1; white-space: nowrap; }
.aggregate-group-total strong { color: var(--ink); font-size: var(--font-body); font-weight: 650; }
.aggregate-group-metrics span { white-space: nowrap; }
.aggregate-group-metrics strong:not(.up, .down) { color: var(--text); }
.aggregate-group-summary p { margin: 4px 0 0; color: var(--muted); font-size: var(--font-caption); }
.aggregate-group-items { display: flex; flex-wrap: wrap; align-content: flex-start; gap: 6px; margin-top: 10px; }
.aggregate-group-items button, .aggregate-group-static {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  max-width: 100%;
  min-height: 30px;
  border: 1px solid var(--line);
  border-radius: 5px;
  background: var(--soft);
  color: var(--text);
  padding: 5px 8px;
  font-size: var(--font-caption);
  line-height: 1.35;
  overflow-wrap: anywhere;
}
.aggregate-group-items button:hover, .aggregate-group-items button:focus-visible { border-color: var(--selection-border); background: var(--selection); color: var(--accent); }
.aggregate-group-items small { color: var(--muted); font-size: 11px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.aggregate-group-static, .aggregate-group-empty { color: var(--muted); font-size: var(--font-caption); }
.aggregate-group-expand { display: none; }
@media (max-width: 860px) {
  .aggregate-group-list { grid-template-columns: minmax(0, 1fr); }
  .aggregate-group-card, .aggregate-group-card:nth-child(even) { border-left: 0; padding-inline: 0; }
}
@media (max-width: 680px) {
  .aggregate-group-card { padding-block: 12px; }
  .aggregate-group-metrics { column-gap: 10px; }
  .aggregate-group-items button, .aggregate-group-static { min-height: 34px; }
  .aggregate-group-list:not(.mobile-expanded) .aggregate-group-card:nth-of-type(n+5) { display: none; }
  .aggregate-group-expand { display: flex; min-height: 38px; align-items: center; justify-content: center; gap: 6px; border: 1px solid var(--line); border-radius: 6px; background: var(--surface); color: var(--text); font-size: 12px; font-weight: 650; }
  .aggregate-group-expand:hover { border-color: var(--control-hover); color: var(--accent); }
  .aggregate-group-expand svg { transition: transform 160ms ease; }
  .aggregate-group-expand svg.expanded { transform: rotate(180deg); }
}
@media (max-width: 380px) {
  .aggregate-group-heading { column-gap: 10px; }
  .aggregate-group-title { column-gap: 8px; }
  .aggregate-group-total { padding-left: 8px; }
  .aggregate-group-metrics.with-coverage { display: contents; }
}
</style>
