<script setup lang="ts">
import { computed } from "vue"
import { formatKnownNumber } from "../utils/format"
import type { PresentationSlide } from "../types/presentation"

const props = defineProps<{
  posts?: PresentationSlide["posts"]
  comments?: PresentationSlide["comments"]
  nodeLabel: (node: string) => string
}>()
const metrics = [
  { key: "favorites", label: "收藏" },
  { key: "thanks", label: "感谢" },
  { key: "replies", label: "回复" },
] as const

const items = computed(() => {
  if (props.comments) return props.comments.map(comment => ({
    id: comment.id, url: comment.url, title: comment.topic_title || "相关帖子",
    quote: comment.text, date: comment.date, context: comment.username,
    value: comment.thanks, metric: "感谢",
  }))
  return (props.posts || []).filter(post => post.rank).map(post => {
    const byFavorites = post.ranking_metric === "favorites"
    const secondary = byFavorites ? post.thanks : post.favorites
    const context = [props.nodeLabel(post.node).split(" · ")[0]]
    if (post.replies != null) context.push(`${formatKnownNumber(post.replies)} 回复`)
    if (secondary != null) context.push(`${formatKnownNumber(secondary)} ${byFavorites ? '感谢' : '收藏'}`)
    return {
      id: post.id, url: post.url, title: post.title, quote: "", date: post.date, context: context.join(" · "),
      value: byFavorites ? post.favorites : post.thanks, metric: byFavorites ? "收藏" : "感谢",
    }
  })
})
const maximum = computed(() => items.value[0]?.value || 1)
</script>

<template>
  <ol v-if="items.length" class="deck-ranking">
    <li v-for="(item, index) in items" :key="item.id" class="deck-ranking-item">
      <span class="deck-position" aria-hidden="true">{{ String(index + 1).padStart(2, "0") }}</span>
      <div class="deck-entry" :class="{ 'deck-reply': item.quote }">
        <blockquote v-if="item.quote" :cite="item.url">{{ item.quote }}</blockquote>
        <h3><a :href="item.url" target="_blank" rel="noreferrer">{{ item.title }}</a></h3>
        <div class="deck-meta"><time>{{ item.date }}</time><span>{{ item.context }}</span></div>
      </div>
      <div class="deck-score">
        <span class="deck-track" aria-hidden="true"><i :style="{ width: ((item.value || 0) / maximum * 100) + '%' }"></i></span>
        <strong class="deck-rank-value">{{ formatKnownNumber(item.value ?? undefined) }}<span>{{ item.metric }}</span></strong>
      </div>
    </li>
  </ol>
  <div v-else class="deck-ranking-single">
    <article v-for="post in posts" :key="post.id" class="deck-case">
      <header><span>{{ post.badge }}</span><time>{{ post.date }}</time></header>
      <h3><a :href="post.url" target="_blank" rel="noreferrer">{{ post.title }}</a></h3>
      <blockquote v-if="post.excerpt">{{ post.excerpt }}</blockquote>
      <p v-if="post.note">{{ post.note }}</p>
      <footer>
        <small>{{ nodeLabel(post.node).split(" · ")[0] }} · #{{ post.id }}</small>
        <dl>
          <div v-for="metric in metrics" :key="metric.key"><dt>{{ metric.label }}</dt><dd>{{ formatKnownNumber(post[metric.key] ?? undefined) }}</dd></div>
        </dl>
      </footer>
    </article>
  </div>
</template>

<style scoped>
.deck-ranking { display: grid; flex: 1; padding: 0; margin: 0; list-style: none; font-variant-numeric: tabular-nums; }
.deck-ranking-item { display: grid; grid-template-columns: 36px minmax(0, 1fr) 30%; gap: 20px; align-items: center; padding-block: 8px; border-top: 1px solid var(--line); }
.deck-position { color: var(--muted); font-size: 18px; font-weight: 600; text-align: center; }
.deck-entry { display: grid; gap: 5px; overflow-wrap: anywhere; }
h3, blockquote { margin: 0; font-size: 17px; font-weight: 600; line-height: 1.45; color: var(--ink); }
h3 a { color: inherit; text-decoration: none; text-underline-offset: 4px; }
h3 a:hover { color: var(--accent); text-decoration: underline; }
.deck-meta, blockquote + h3 { color: var(--muted); font-size: 13px; line-height: 1.5; font-weight: 400; }
.deck-meta { display: flex; align-items: baseline; flex-wrap: wrap; gap: 0 12px; }
.deck-entry blockquote + h3 { color: var(--accent); }
.deck-score { display: grid; grid-template-columns: 1fr 104px; align-items: center; gap: 12px; }
.deck-track, .deck-track i { display: block; height: 8px; border-radius: 2px; background: var(--track); }
.deck-track i { background: var(--blue); }
.deck-rank-value { color: var(--ink); font-size: 22px; text-align: right; white-space: nowrap; }
.deck-rank-value span { margin-left: 6px; color: var(--muted); font-size: 13px; font-weight: 500; }
@container (min-width: 1000px) and (min-height: 600px) {
  .deck-position { font-size: 22px; }
  .deck-entry { gap: 8px; }
  .deck-entry h3, .deck-entry blockquote { font-size: 19px; }
  .deck-entry blockquote + h3, .deck-meta { font-size: 15px; }
  .deck-score { grid-template-columns: 1fr 130px; gap: 20px; }
  .deck-rank-value { font-size: 26px; }
  .deck-rank-value span { font-size: 15px; }
}
@container (min-width: 760px) and (max-height: 599px) {
  .deck-reply { grid-template-columns: auto 1fr; gap: 3px 14px; }
  .deck-entry blockquote { grid-column: 1 / -1; }
}
@container (min-width: 760px) and (max-height: 515px) {
  .deck-ranking-item { gap: 12px; padding-block: 5px; grid-template-columns: 30px minmax(0, 1fr) 26%; }
  .deck-entry { gap: 3px 12px; }
  .deck-entry h3, .deck-entry blockquote { font-size: 15px; line-height: 1.4; }
  .deck-entry blockquote + h3, .deck-meta { font-size: 12px; }
  .deck-rank-value { font-size: 19px; }
}
@media (max-width: 900px) {
  .deck-ranking { align-content: start; }
  .deck-ranking-item { grid-template-columns: auto 1fr; gap: 5px 12px; padding-block: 12px; }
  .deck-position, .deck-rank-value { font-size: 16px; }
  .deck-score { grid-template-columns: 1fr auto; }
  .deck-track, .deck-track i { height: 5px; }
  .deck-entry { grid-column: 1 / -1; grid-row: 2; grid-template-columns: 1fr; gap: 4px; }
  .deck-entry h3, .deck-entry blockquote { font-size: 15px; }
  .deck-entry blockquote + h3, .deck-meta { font-size: 12px; }
}

.deck-ranking-single { display: grid; gap: 16px; }
.deck-case { display: flex; flex-direction: column; gap: 12px; overflow-wrap: anywhere; }
header { display: flex; align-items: baseline; justify-content: space-between; flex-wrap: wrap; gap: 6px 12px; font-size: 12px; }
header span { color: var(--text); font-weight: 650; }
time, small { color: var(--muted); font-variant-numeric: tabular-nums; }
.deck-case blockquote { color: var(--text); font-weight: 400; }
.deck-case p { margin: 0; color: var(--muted); }
footer { display: grid; gap: 10px; min-width: 0; }
small { font-size: 12px; line-height: 1.6; overflow-wrap: anywhere; }
dl { display: flex; flex-wrap: wrap; gap: 8px 16px; margin: 0; }
dl > div, dt { display: inline-flex; align-items: center; gap: 4px; }
dt { color: var(--muted); font-size: 12px; }
dd { margin: 0; font-size: 13px; font-weight: 650; font-variant-numeric: tabular-nums; }
</style>
