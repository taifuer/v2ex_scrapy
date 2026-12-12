<script setup lang="ts">
import { ref } from "vue"
import { ChevronDown } from "@lucide/vue"

const expanded = ref(false)
</script>

<template>
  <div class="metric-grid metric-strip" :class="{ expanded }">
    <slot />
    <button type="button" class="metrics-toggle" :aria-expanded="expanded" @click="expanded = !expanded">
      {{ expanded ? "收起指标" : "更多指标" }} <ChevronDown :size="14" aria-hidden="true" />
    </button>
  </div>
</template>

<style scoped>
.metrics-toggle { display: none; }
@media (max-width: 680px) {
  .metric-strip:not(.expanded) :deep(.metric:nth-child(n+3)) { display: none; }
  .metrics-toggle { grid-column: 1 / -1; display: flex; gap: 4px; align-items: center; justify-content: center; min-height: 34px; border: 0; background: var(--surface); color: var(--muted); font-size: var(--font-caption); }
  .expanded .metrics-toggle svg { transform: rotate(180deg); }
}
</style>
