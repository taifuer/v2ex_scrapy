<script setup lang="ts">
import RankingPagination from "../components/RankingPagination.vue"
import { onMounted } from "vue"
import MetricStrip from "../components/MetricStrip.vue"
import ViewSectionNav from "../components/ViewSectionNav.vue"
import { formatCommentContent, formatDateTime, formatNumber } from "../utils/format"
import PageHeader from "../components/PageHeader.vue"
import type { InteractionRanking } from "../types/analytics"

defineProps<{
  summary: any
  engagement: any
  interactionRanking: InteractionRanking
  displayedPosts: any[]
  displayedComments: any[]
  postPage: number
  commentPage: number
  postPageCount: number
  commentPageCount: number
  rankingPageSize: number
  topPostsLength: number
}>()
const emit = defineEmits<{
  "update:interactionRanking": [value: InteractionRanking]
  "update:postPage": [value: number]
  "update:commentPage": [value: number]
  ready: []
}>()
onMounted(() => emit("ready"))

function displayIndex(index: number) { return index + 1 }
</script>

<template>
  <section class="view-section">
    <PageHeader title="互动" description="比较不同时期发布的内容目前累计获得的点击、收藏、感谢与投票。" />
    <MetricStrip class="five">
      <article class="metric"><span>点击</span><strong>{{ formatNumber(summary.clicks) }}</strong><em>帖子累计浏览量</em></article>
      <article class="metric"><span>收藏</span><strong>{{ formatNumber(summary.favorites) }}</strong><em>{{ formatNumber(summary.favoriteRate, 2) }}/千次点击</em></article>
      <article class="metric"><span>帖子感谢</span><strong>{{ formatNumber(summary.topicThanks) }}</strong><em>{{ formatNumber(summary.topicThankRate, 2) }}/千次回复</em></article>
      <article class="metric"><span>投票</span><strong>{{ formatNumber(summary.votes) }}</strong><em>{{ formatNumber(summary.voteRate, 1) }}/千帖子</em></article>
      <article class="metric"><span>评论感谢</span><strong>{{ formatNumber(summary.commentThanks) }}</strong><em>按评论发布时间统计</em></article>
    </MetricStrip>
    <ViewSectionNav :items="[
      { id: 'engagement-trends', label: '互动趋势' },
      { id: 'engagement-posts', label: '热门帖子' },
      { id: 'engagement-comments', label: '热门评论' },
    ]" />
    <div class="chart-grid two">
      <article id="engagement-trends" class="analysis-block section-anchor">
        <header><h2>互动规模变化</h2><p>各指标使用独立刻度并共享时间指针；帖子互动按帖子发布时间统计，评论感谢按评论发布时间统计。</p></header>
        <div id="engagement-volume" class="chart engagement-lane-chart"></div>
      </article>
      <article class="analysis-block">
        <header><h2>互动效率变化</h2><p>各指标使用独立刻度，换算为每千次点击、回复或每千个帖子的互动量。</p></header>
        <div id="engagement-efficiency" class="chart engagement-lane-chart"></div>
      </article>
    </div>
    <article id="engagement-posts" class="leader-board interaction-ranking section-anchor">
      <header class="ranking-header">
        <div>
          <h2>热门帖子</h2><p>按全历史累计互动选取前 200 个帖子。</p>
          <p v-if="interactionRanking === 'score'" class="score-formula">综合得分：回复 + 收藏 × 3 + 感谢 × 5 + 投票 × 2 + ln(点击 + 1)。</p>
        </div>
        <div class="control-group interaction-metric-control">
          <span>排序指标</span>
          <div class="segmented compact-segmented" aria-label="热门帖子排序指标">
            <button :class="{ active: interactionRanking === 'score' }" @click="emit('update:interactionRanking', 'score')">综合</button>
            <button :class="{ active: interactionRanking === 'favorite_count' }" @click="emit('update:interactionRanking', 'favorite_count')">收藏</button>
            <button :class="{ active: interactionRanking === 'thank_count' }" @click="emit('update:interactionRanking', 'thank_count')">感谢</button>
            <button :class="{ active: interactionRanking === 'votes' }" @click="emit('update:interactionRanking', 'votes')">投票</button>
            <button :class="{ active: interactionRanking === 'clicks' }" @click="emit('update:interactionRanking', 'clicks')">点击</button>
          </div>
        </div>
      </header>
      <div class="content-list interaction-post-list">
        <a v-for="(post, index) in displayedPosts" :key="post.id" class="content-list-row" :href="`https://www.v2ex.com/t/${post.id}`" target="_blank" rel="noreferrer">
          <span class="content-list-rank">{{ (postPage - 1) * rankingPageSize + displayIndex(index) }}</span>
          <span class="content-list-main"><strong>{{ post.title }}</strong><small>{{ formatDateTime(post.create_at) }} · {{ post.node_label }} · #{{ post.id }}</small></span>
          <em class="content-list-value">{{ formatNumber(post.value, interactionRanking === 'score' ? 1 : 0) }}<template v-if="interactionRanking === 'score'"> 分</template></em>
        </a>
      </div>
      <RankingPagination :model-value="postPage" @update:model-value="emit('update:postPage', $event)"
        :page-count="postPageCount" label="热门帖子分页"
        :summary="`Top ${formatNumber(topPostsLength)}`" />
    </article>
    <article id="engagement-comments" class="leader-board interaction-ranking section-anchor">
      <header><h2>热门评论</h2><p>按全历史累计感谢选取前 500 条评论，排除感谢数异常的账号 usdc。</p></header>
      <div class="comment-ranking-list">
        <a v-for="(comment, index) in displayedComments" :key="comment.id" class="comment-ranking-row" :href="`https://www.v2ex.com/t/${comment.topic_id}#r_${comment.id}`" target="_blank" rel="noreferrer">
          <span class="comment-rank">{{ (commentPage - 1) * rankingPageSize + displayIndex(index) }}</span>
          <span class="comment-ranking-main"><strong>{{ formatCommentContent(comment.content) }}</strong><small>{{ formatDateTime(comment.create_at) }} · {{ comment.commenter }} · {{ comment.topic_title }} · #{{ comment.no }}</small></span>
          <em>{{ formatNumber(comment.thank_count) }} 感谢</em>
        </a>
      </div>
      <RankingPagination :model-value="commentPage" @update:model-value="emit('update:commentPage', $event)"
        :page-count="commentPageCount" label="热门评论分页"
        :summary="`Top ${formatNumber(engagement.top_comments.length)}`" />
    </article>
  </section>
</template>
