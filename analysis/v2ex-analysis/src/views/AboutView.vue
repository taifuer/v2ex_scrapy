<script setup lang="ts">
type AboutSummary = {
  startPeriod: string
  endPeriod: string
  participants: number
  topics: number
  comments: number
  coverage: {
    topics: number
    contentTerms: number
    nodes: number
    members: number
  }
}

defineProps<{ summary: AboutSummary }>()
const emit = defineEmits<{ catalog: [] }>()

function formatCompactNumber(value: number) {
  if (value < 10_000) return value.toLocaleString("zh-CN")
  return `${(value / 10_000).toLocaleString("zh-CN", { maximumFractionDigits: 1 })} 万`
}

</script>

<template>
  <section class="view-section about-view">
    <article class="about-document">
      <header class="about-document-header">
        <h2>关于本站</h2>
        <p>
          本站是一个基于 <a href="https://www.v2ex.com/" target="_blank" rel="noreferrer">V2EX</a>
          公开数据构建的非官方社区观察项目。交流反馈、数据更正或移除请求请联系
          <a href="mailto:taifu@taifua.com">邮箱</a>。
        </p>
      </header>

      <section>
        <h2>分析内容</h2>
        <div class="about-summary-grid">
          <div>
            <h3>数据概况</h3>
            <ul class="about-definitions about-summary-list">
              <li><strong>数据范围：</strong>{{ summary.startPeriod }} 至 {{ summary.endPeriod }}</li>
              <li><strong>参与用户：</strong>{{ formatCompactNumber(summary.participants) }}</li>
              <li><strong>有效帖子：</strong>{{ formatCompactNumber(summary.topics) }}</li>
              <li><strong>评论：</strong>{{ formatCompactNumber(summary.comments) }}</li>
            </ul>
          </div>
          <div>
            <h3>分析覆盖</h3>
            <ul class="about-definitions about-summary-list">
              <li><strong>重点话题：</strong>{{ summary.coverage.topics.toLocaleString("zh-CN") }} 个</li>
              <li><strong>可检索标题关键词：</strong>{{ summary.coverage.contentTerms.toLocaleString("zh-CN") }} 个</li>
              <li><strong>收录节点：</strong>{{ summary.coverage.nodes.toLocaleString("zh-CN") }} 个</li>
              <li><strong>成员详情：</strong>{{ summary.coverage.members.toLocaleString("zh-CN") }} 位</li>
            </ul>
          </div>
        </div>
        <p class="about-scope">参与用户按公开发帖或评论账号去重。节点累计达到 50 个有效帖子后收录详情；成员详情收录部分活跃账号。</p>
        <ul class="about-question-list">
          <li><a href="?tab=overview&overview=trend">社区规模如何变化？</a><span>查看帖子、评论、成员和互动规模的长期趋势，以及月度、年度汇总。</span></li>
          <li><a href="?tab=content&view=topics">社区在讨论什么？</a><span>从 V2EX 原始话题、标题关键词和节点观察关注方向与结构迁移。</span></li>
          <li><a href="?tab=content&view=lifecycle">讨论如何展开？</a><span>查看回复覆盖、首条回复速度、参与用户、楼主参与和讨论强度。</span></li>
          <li><a href="?tab=engagement">哪些内容获得更多反馈？</a><span>比较热门帖子、热门评论，并在话题、标题关键词和节点详情中查看代表内容。</span></li>
          <li><a href="?tab=observations">哪些变化值得继续追踪？</a><span>结合长期数据、代表内容与已知社区事件阅读离线点评。</span></li>
        </ul>
      </section>

      <section>
        <h2>数据说明</h2>
        <div class="about-prose">
          <h3>话题与标题关键词</h3>
          <ul class="about-definitions">
            <li><strong>话题。</strong>帖子携带的 V2EX 原始标签。同义写法合并统计，一篇帖子可以有多个话题。</li>
            <li><strong>标题关键词。</strong>通过标题分词、同义写法合并和人工词表识别产品、事件和概念。同一关键词在每个标题中只计一次，话题与标题关键词分别计数。</li>
            <li><strong>关键词筛选。</strong>普通词至少出现 20 次，人工复核的 AI 与理财实体可放宽至 10 次。收录时结合词义、使用时间、作者和节点覆盖，并过滤泛词及集中推广的表达。歧义词优先保留“中国移动”“云原生”等完整组合。</li>
            <li><strong>代表评论。</strong>话题和标题关键词按当前范围逐年保留感谢 Top 10 后合并，节点按全部历史逐年合并并最多展示 100 条；只收录至少获得 3 次感谢的评论，并保留文字、作者、时间和来源帖子。纯图片或视频评论以类型提示展示，点击可查看原帖。</li>
          </ul>
          <h3>数据来源与时间</h3>
          <p>数据来自 V2EX 可访问的公开页面，默认统计至最近一个完整月。帖子与评论按各自的发布时间归期，新增成员按公开档案中的注册时间统计。</p>
          <p>浏览、收藏、感谢和回复数取抓取时的累计值。未公开的互动数记为未知；规模分布按已知值计算占比。</p>

          <h3>许可与访问统计</h3>
          <p>项目源码采用 MIT 许可，原帖与评论的权利归原权利人。线上站点使用百度统计记录访问量。</p>
        </div>
      </section>

      <footer class="about-links">
        <a href="?tab=about&about=catalog" @click.prevent="emit('catalog')">查看收录数据</a>
        <a href="https://github.com/taifuer/v2ex_scrapy" target="_blank" rel="noreferrer">查看开源项目</a>
        <a href="https://www.v2ex.com/" target="_blank" rel="noreferrer">访问 V2EX</a>
      </footer>
    </article>
  </section>
</template>
