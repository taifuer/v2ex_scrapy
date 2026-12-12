<script setup lang="ts">
import { onMounted } from "vue"
import MetricTile from "../components/MetricTile.vue"
import { periodDelta } from "../utils/periodAnalysis"

const props = defineProps<{
  summary: Record<string, number>
  previous: Record<string, number>
  activityState: "loading" | "ready" | "error"
  activityMetric: "topics" | "comments"
}>()

const emit = defineEmits<{
  ready: []
  retry: []
  "select-activity-metric": [metric: "topics" | "comments"]
}>()

function formatNumber(value: number | undefined) {
  return Number(value || 0).toLocaleString("zh-CN")
}

function change(key: string) {
  return periodDelta(props.summary[key], props.previous[key])
}

onMounted(() => emit("ready"))
</script>

<template>
  <section class="view-section">
    <div class="metric-grid six">
      <MetricTile label="帖子" :value="formatNumber(summary.topics)" :delta="change('topics')" />
      <MetricTile label="评论" :value="formatNumber(summary.comments)" :delta="change('comments')" />
      <MetricTile label="新增成员" :value="formatNumber(summary.members)" :delta="change('members')" />
      <MetricTile label="点击" :value="formatNumber(summary.clicks)" note="帖子累计浏览量" compact />
      <MetricTile label="收藏" :value="formatNumber(summary.favorites)" :delta="change('favorites')" />
      <MetricTile label="帖子感谢" :value="formatNumber(summary.thanks)" :delta="change('thanks')" />
    </div>
    <article class="analysis-block full overview-panel">
      <div class="overview-lanes">
        <header><h2>社区规模与参与</h2><p>成员按注册时间，帖子和评论按发布时间统计。</p></header>
        <div id="overview-trend" class="chart overview-metric-chart"></div>
        <header><h2>帖子互动反馈</h2><p>按帖子发布时间汇总累计浏览、收藏与帖子收到的感谢。</p></header>
        <div id="overview-participation" class="chart overview-metric-chart"></div>
      </div>
    </article>
    <article id="activity-panel" class="analysis-block full">
      <header class="activity-chart-header">
        <div><h2>活跃时段</h2><p>按北京时间统计，颜色越深，该时段累计{{ activityMetric === "topics" ? "发帖" : "评论" }}越多。</p></div>
        <div class="segmented activity-metric-toggle" aria-label="活跃时段指标">
          <button type="button" :class="{ active: activityMetric === 'topics' }" :aria-pressed="activityMetric === 'topics'" @click="emit('select-activity-metric', 'topics')">发帖</button>
          <button type="button" :class="{ active: activityMetric === 'comments' }" :aria-pressed="activityMetric === 'comments'" @click="emit('select-activity-metric', 'comments')">评论</button>
        </div>
      </header>
      <div class="activity-plot">
        <div id="activity-heatmap" class="chart heatmap" :class="{ pending: activityState !== 'ready' }"></div>
        <div v-if="activityState !== 'ready'" class="activity-status" role="status">
          <button v-if="activityState === 'error'" class="text-action" @click="emit('retry')">活跃时段加载失败，重试</button>
          <span v-else class="loading-spinner"></span>
        </div>
      </div>
    </article>
  </section>
</template>

<style scoped>
.overview-lanes { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 36px; }
.overview-lanes header { margin-top: 0; }
.overview-lanes .chart { min-width: 0; grid-row: 2; }
.activity-plot { position: relative; }
.activity-status { position: absolute; inset: 0; display: grid; place-items: center; }
.pending { visibility: hidden; }
@media (max-width: 940px) {
  .overview-lanes { grid-template-columns: minmax(0, 1fr); }
  .overview-lanes .chart { grid-row: auto; }
  .overview-lanes header:nth-of-type(2) { padding-top: 16px; border-top: 1px solid var(--line); }
}
</style>
