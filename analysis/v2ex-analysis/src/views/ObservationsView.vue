<script setup lang="ts">
defineProps<{ observations: any }>()
</script>

<template>
  <section class="view-section observations-view">
    <div class="observation-brief">
      <h2>{{ observations.headline.title }}</h2>
      <div class="observation-range">{{ observations.metadata.analysis_start }} 至 {{ observations.metadata.analysis_end }}</div>
      <p>{{ observations.headline.summary }}</p>
      <div class="observation-headline-metrics">
        <div v-for="metric in observations.headline.metrics" :key="metric.label">
          <span>{{ metric.label }}</span><strong>{{ metric.value }}</strong>
        </div>
      </div>
    </div>

    <div class="observation-grid">
      <article v-for="(item, index) in observations.observations" :key="item.id" class="observation-item">
        <header>
          <div class="observation-meta"><span class="observation-index">{{ String(Number(index) + 1).padStart(2, "0") }}</span>{{ item.category }}</div>
          <h3>{{ item.title }}</h3>
        </header>
        <p class="observation-summary">{{ item.summary }}</p>
        <p class="observation-interpretation">{{ item.interpretation }}</p>
        <div class="observation-stats">
          <div v-for="stat in item.stats" :key="stat.label"><span>{{ stat.label }}</span><strong>{{ stat.value }}</strong></div>
        </div>
        <footer>
          <div class="observation-links">
            <a v-for="link in item.links" :key="link.href" :href="link.href">{{ link.label }}</a>
            <a v-if="item.source" :href="item.source.url" target="_blank" rel="noreferrer">{{ item.source.action || "查看来源" }}</a>
          </div>
          <span v-if="item.source" class="observation-source">{{ item.source.date }} · {{ item.source.label }}</span>
        </footer>
      </article>
    </div>
  </section>
</template>
