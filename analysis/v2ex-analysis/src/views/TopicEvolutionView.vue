<script setup lang="ts">
import { onMounted } from "vue"
import AggregateGroupCards from "../components/AggregateGroupCards.vue"
import AggregateGroupTrend from "../components/AggregateGroupTrend.vue"
import DeferredSection from "../components/DeferredSection.vue"
import MetricTile from "../components/MetricTile.vue"
import PageHeader from "../components/PageHeader.vue"
import RankedColumns from "../components/RankedColumns.vue"
import StageHotspots from "../components/StageHotspots.vue"
import ViewSectionNav from "../components/ViewSectionNav.vue"
import type { Grain, RankedColumn, RankedItem } from "../types/analytics"
import type { StageHotspot } from "../utils/stageHotspots"
import { formatNumber } from "../utils/format"

defineProps<{
  summary: any
  previousSummary: any
  postSummary: any
  topLimit: number
  trendLimit: number
  evolutionChartStyle: Record<string, string>
  rankingColumns: RankedColumn[]
  groups: any[]
  groupRows: any[]
  groupCards: any[]
  groupsLoading: boolean
  groupsError: string
  stageHotspots: StageHotspot[]
  stagePeriods: string[]
  periodTotals: Record<string, number>
  fromPeriod: string
  toPeriod: string
  grain: Grain
}>()

const emit = defineEmits<{
  "update:topLimit": [limit: number]
  "update:trendLimit": [limit: number]
  select: [item: RankedItem, column: RankedColumn]
  selectGroupTopic: [key: string, action?: string]
  selectStageTopic: [key: string]
  ready: []
  trendReady: []
  groupsReady: []
}>()

function change(current: number, previous: number) {
  return previous ? ((current - previous) / previous) * 100 : 0
}

function formatPercent(value: number, signed = false) {
  return `${signed && value > 0 ? "+" : ""}${value.toFixed(1)}%`
}

function selectItem(item: RankedItem, column: RankedColumn) {
  emit("select", item, column)
}

function selectGroupTopic(key: string, action?: string) {
  emit("selectGroupTopic", key, action)
}

onMounted(() => emit("ready"))
</script>

<template>
  <section class="view-section">
    <PageHeader title="话题演变" description="默认展示所选时间范围内帖子数最多的话题；点击话题即可查看详情。" />

    <div class="metric-grid six">
      <MetricTile label="帖子" :value="formatNumber(summary.topics)" :note="`较上期 ${formatPercent(change(summary.topics, previousSummary.topics), true)}`" :down="change(summary.topics, previousSummary.topics) < 0" />
      <MetricTile label="评论" :value="formatNumber(summary.comments)" :note="`较上期 ${formatPercent(change(summary.comments, previousSummary.comments), true)}`" :down="change(summary.comments, previousSummary.comments) < 0" />
      <MetricTile label="月均帖子" :value="formatNumber(postSummary.monthlyTopics)" note="所选时间范围" />
      <MetricTile label="平均回复" :value="formatNumber(summary.topics ? summary.replies / summary.topics : 0, 1)" note="本区间帖子的累计回复" />
      <MetricTile label="零回复率" :value="formatPercent(summary.zeroReplyRate)" :note="`${formatNumber(summary.zeroReplies)} 个帖子`" />
      <MetricTile label="活跃收录话题" :value="formatNumber(postSummary.activeTags)" note="所选时间范围内有发帖" />
    </div>

    <ViewSectionNav :items="[
      { id: 'topic-evolution-panel', label: '话题演变' },
      { id: 'topic-stage-panel', label: '阶段热点' },
      { id: 'topic-trend-panel', label: '话题趋势' },
      { id: 'group-trend-panel', label: '话题板块' },
    ]" />

    <article id="topic-evolution-panel" class="analysis-block full section-anchor">
      <header class="block-header-with-control">
        <div><h2>各期话题排名</h2><p>每列展示该月或该年帖子数最多的话题，行表示当期排名；颜色越深，帖子数越多，拖动底部时间条可浏览历史。</p></div>
        <div class="segmented compact-segmented" aria-label="话题数量">
          <button :class="{ active: topLimit === 10 }" @click="emit('update:topLimit', 10)">Top 10</button>
          <button :class="{ active: topLimit === 20 }" @click="emit('update:topLimit', 20)">Top 20</button>
          <button :class="{ active: topLimit === 30 }" @click="emit('update:topLimit', 30)">Top 30</button>
        </div>
      </header>
      <div id="topic-evolution" class="chart evolution-heatmap" :style="evolutionChartStyle"></div>
      <RankedColumns :columns="rankingColumns" @select="selectItem" />
      <p class="chart-caption">热门话题按所选区间的帖子数排序。上升和下降比较最近 12 个完整月与此前 12 个月的帖子占比，以所选结束月份为准。</p>
    </article>

    <StageHotspots
      id="topic-stage-panel"
      :items="stageHotspots"
      :periods="stagePeriods"
      entity-label="话题"
      @select="emit('selectStageTopic', $event)"
    />

    <DeferredSection id="topic-trend-panel" class="topic-trend-view section-anchor" aria-label="话题趋势分析" @visible="emit('trendReady')">
      <article class="analysis-block full">
        <header class="block-header-with-control">
          <div><h2>话题趋势</h2><p>查看所选区间主要话题的帖子数变化，点击折线可打开话题详情。</p></div>
          <div class="segmented compact-segmented" aria-label="趋势话题数量">
            <button :class="{ active: trendLimit === 10 }" @click="emit('update:trendLimit', 10)">Top 10</button>
            <button :class="{ active: trendLimit === 20 }" @click="emit('update:trendLimit', 20)">Top 20</button>
            <button :class="{ active: trendLimit === 30 }" @click="emit('update:trendLimit', 30)">Top 30</button>
          </div>
        </header>
        <div id="topic-trend" class="chart tall"></div>
      </article>
    </DeferredSection>

    <DeferredSection id="group-trend-panel" v-slot="{ visible }" class="topic-group-section section-anchor" @visible="emit('groupsReady')">
      <article class="analysis-block full">
        <header><h2>话题板块趋势</h2><p>比较各板块的帖子占比随时间的变化。</p></header>
        <AggregateGroupTrend
          v-if="visible"
          :groups="groups"
          :rows="groupRows"
          :period-totals="periodTotals"
          :from-period="fromPeriod"
          :to-period="toPeriod"
          :grain="grain"
        />
        <div v-else class="chart"></div>
      </article>
      <article class="analysis-block full aggregate-group-panel">
        <header>
          <h2>话题板块</h2>
          <p>按 V2EX 原始话题和节点归类，板块内按帖子去重；同一帖子可归入多个板块。</p>
        </header>
        <AggregateGroupCards
          v-if="visible && !groupsLoading && !groupsError"
          embedded
          :cards="groupCards"
          count-label="相关帖子"
          item-label="主要话题"
          empty-text="暂无符合展示条件的话题"
          @select="selectGroupTopic"
        />
        <div v-else-if="groupsError" class="empty-state"><p>{{ groupsError }}</p><button class="text-action" @click="emit('groupsReady')">重新加载</button></div>
        <div v-else class="loading"><span v-if="visible" class="loading-spinner"></span></div>
        <p class="chart-caption">展示至少涉及 3 帖且占板块 1% 的话题，以及累计达到 100 帖的话题。推广、拼车、免费和优惠节点除外。</p>
      </article>
    </DeferredSection>
  </section>
</template>
