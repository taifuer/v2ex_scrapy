<script setup lang="ts">
import { computed, ref, watch } from "vue"
import type { RepresentativeComment, RepresentativeCommentSummary } from "../types/analytics"
import { formatCommentContent, formatDateTime, formatNumber } from "../utils/format"
import RankingPagination from "./RankingPagination.vue"
import LoadingState from "./LoadingState.vue"

const props = withDefaults(defineProps<{
  comments?: RepresentativeComment[]
  summary?: RepresentativeCommentSummary
  title?: string
  emptyText?: string
  loading?: boolean
  error?: string
  period?: string
  description?: string
}>(), {
  comments: () => [],
  summary: () => ({}),
  title: "代表评论",
  emptyText: "相关帖子暂无至少获得 3 次感谢的代表评论。",
  loading: false,
  error: "",
  period: "",
  description: "",
})

const page = ref(1)
const emit = defineEmits<{ retry: [] }>()
const pageSize = 10
const pageCount = computed(() => Math.max(1, Math.ceil(props.comments.length / pageSize)))
const displayed = computed(() => props.comments.slice(
  (page.value - 1) * pageSize,
  page.value * pageSize,
))
const description = computed(() => {
  if (props.description) return props.description
  const thanked = Number(props.summary.thanked_comments || 0)
  const thanks = Number(props.summary.comment_thanks || 0)
  const scope = props.period ? `${props.period} 发布的相关帖子` : "全部历史相关帖子"
  if (!thanked) return `按累计感谢数展示${scope}中至少获得 3 次感谢的评论。`
  return `${scope}中有 ${formatNumber(thanked)} 条评论至少获得 3 次感谢，累计 ${formatNumber(thanks)} 次；这里展示 Top ${formatNumber(props.comments.length)}。`
})

watch(() => props.comments, () => { page.value = 1 })
watch(pageCount, count => {
  if (page.value > count) page.value = count
})
</script>

<template>
  <section class="entity-representative-comments">
    <header class="content-section-header">
      <div><h3>{{ title }}</h3><p>{{ description }}</p></div>
    </header>
    <div v-if="loading" class="loading compact-loading"><span class="loading-spinner"></span></div>
    <LoadingState v-else-if="error" inline :label="error" @retry="emit('retry')" />
    <div v-else class="comment-ranking-list entity-comment-list">
      <a
        v-for="(comment, index) in displayed"
        :key="comment.id"
        class="comment-ranking-row"
        :href="`https://www.v2ex.com/t/${comment.topic_id}#r_${comment.id}`"
        target="_blank"
        rel="noreferrer"
      >
        <span class="comment-rank">{{ (page - 1) * pageSize + index + 1 }}</span>
        <span class="comment-ranking-main">
          <strong>{{ formatCommentContent(comment.content) }}</strong>
          <small>{{ formatDateTime(comment.create_at) }} · {{ comment.commenter }} · {{ comment.topic_title }} · #{{ comment.no }}</small>
        </span>
        <em>{{ formatNumber(comment.thank_count) }} 感谢</em>
      </a>
      <p v-if="!comments.length" class="empty-state compact-empty">{{ emptyText }}</p>
    </div>
    <RankingPagination v-if="!loading && !error && comments.length > pageSize" class="detail-pagination" v-model="page"
      :page-count="pageCount" :label="`${title}分页`"
      :summary="`共 ${formatNumber(comments.length)} 条`" />
  </section>
</template>
