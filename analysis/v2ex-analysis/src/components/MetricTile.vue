<script setup lang="ts">
withDefaults(defineProps<{
  label: string
  value: string
  note?: string
  delta?: number | null
  down?: boolean
  compact?: boolean
}>(), {
  down: false,
  compact: false,
})
</script>

<template>
  <article class="metric" :class="{ 'metric-compact': compact }">
    <span>{{ label }}</span>
    <strong>{{ value }}</strong>
    <em v-if="delta != null" :class="{ down: delta < 0, up: delta > 0 }">较上期 {{ delta > 0 ? "+" : "" }}{{ delta.toFixed(1) }}%</em>
    <em v-else-if="note" :class="{ down }">{{ note }}</em>
  </article>
</template>
