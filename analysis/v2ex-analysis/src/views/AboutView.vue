<script setup lang="ts">
type AboutSummary = {
  startPeriod: string
  endPeriod: string
  topicsThrough?: string
  commentsThrough?: string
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
</script>

<template>
  <section class="view-section about-view">
    <article class="about-document">
      <header class="about-document-header">
        <h2>关于本站</h2>
        <p>
          V2EX 看板是基于 <a href="https://v2ex.com/" target="_blank" rel="noreferrer">V2EX</a> 公开数据的非官方社区观察项目。交流反馈、数据更正或移除请联系<a href="mailto:taifu@taifua.com">邮箱</a>。
        </p>
      </header>

      <section>
        <div class="about-summary-grid">
          <div>
            <h2>数据概况</h2>
            <ul class="about-summary-list">
              <li>数据范围<strong>{{ summary.startPeriod }} 至 {{ summary.endPeriod }}</strong></li>
              <li>参与用户<strong>{{ summary.participants.toLocaleString("zh-CN") }}</strong></li>
              <li>有效帖子<strong>{{ summary.topics.toLocaleString("zh-CN") }}</strong></li>
              <li>评论<strong>{{ summary.comments.toLocaleString("zh-CN") }}</strong></li>
            </ul>
          </div>
          <div>
            <h2>分析覆盖</h2>
            <ul class="about-summary-list">
              <li>重点话题<strong>{{ summary.coverage.topics.toLocaleString("zh-CN") }} 个</strong></li>
              <li>可检索标题关键词<strong>{{ summary.coverage.contentTerms.toLocaleString("zh-CN") }} 个</strong></li>
              <li>收录节点<strong>{{ summary.coverage.nodes.toLocaleString("zh-CN") }} 个</strong></li>
              <li>成员详情<strong>{{ summary.coverage.members.toLocaleString("zh-CN") }} 位</strong></li>
            </ul>
          </div>
        </div>
        <p class="about-scope">
          <template v-if="summary.topicsThrough">帖子收录至 {{ summary.topicsThrough }}<template v-if="summary.commentsThrough">，评论收录至 {{ summary.commentsThrough }}</template>。</template>
          参与用户按发帖或评论的账号去重。节点累计达到 50 个有效帖子后收录详情，成员详情仅覆盖部分活跃用户。
        </p>
      </section>

      <section>
        <h2>分析内容</h2>
        <ul class="about-question-list">
          <li><a href="?tab=overview">社区概览</a><span>新增成员、发帖量、评论量与互动趋势，以及月度和年度热门内容。</span></li>
          <li><a href="?tab=content&view=topics">话题与标题关键词</a><span>话题和标题关键词的热度变化、节点分布及各期代表帖子。</span></li>
          <li><a href="?tab=content&view=lifecycle">帖子生命周期</a><span>首次回复用时、参与人数、楼主回复比例及讨论持续时间。</span></li>
          <li><a href="?tab=community">成员参与</a><span>活跃成员的变化，以及成员参与的节点和话题。</span></li>
          <li><a href="?tab=engagement">互动反馈</a><span>帖子浏览、收藏与感谢排名，以及获得较多感谢的评论。</span></li>
          <li><a href="?tab=observations">社区观察</a><span>结合社区事件和原帖解读近十年的变化，并以图表演示主要发现。</span></li>
        </ul>
      </section>

      <section>
        <h2>数据说明</h2>
        <div class="about-prose">
          <h3>话题与标题关键词</h3>
          <ul class="about-definitions">
            <li><strong>话题。</strong>帖子携带的 V2EX 原始标签。同义写法合并统计，一篇帖子可以有多个话题。</li>
            <li><strong>标题关键词。</strong>通过标题分词、同义写法合并和人工词表识别产品、事件和概念。同一关键词在每个标题中只计一次，话题与标题关键词分别计数。</li>
            <li><strong>关键词组。</strong>例如，MBP 归入 MacBook Pro。MacBook 系列汇总 Pro 和 Air 等型号，同一帖子只计一次。各型号也可单独查看。</li>
            <li><strong>关键词筛选。</strong>普通词至少出现 20 次，人工复核的 AI 与理财实体可放宽至 10 次。收录时结合词义、使用时间、作者和节点覆盖，并过滤泛词及集中推广的表达。歧义词优先保留“中国移动”“云原生”等完整组合。</li>
          </ul>
          <h3>代表帖子与评论</h3>
          <p>话题和标题关键词详情按年选出综合互动排名前 10 的帖子和感谢数前 10 的评论，再按所选范围合并。节点详情默认展示全历史榜单，帖子和评论各最多 100 条。代表评论至少获得 3 次感谢。</p>

          <h3>数据来源与时间</h3>
          <p>数据来自 V2EX 公开页面，按北京时间统计。帖子与评论按各自的发布时间统计，新增成员按公开档案中的注册时间统计。浏览、收藏、感谢和回复数为抓取时的累计值，未公开的数值记为未知。</p>
          <p>月报、年报和趋势图包含最新收录的数据。统计区间含未结束的月份时，暂不显示该区间的同比和环比。话题和关键词的升降排名按完整月份比较。</p>
          <p>活跃时段以一小时为单位。例如，周三 10:00 至 11:00 的均值按所选区间内的周三天数计算。两个占比分别以所有周三的总量和整个区间的总量为基数。</p>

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
