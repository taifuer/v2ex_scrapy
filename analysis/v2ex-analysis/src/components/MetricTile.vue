<script setup lang="ts">
withDefaults(defineProps<{
  label: string
  value: string
  note?: string
  delta?: number | null
  compact?: boolean
}>(), {
  compact: false,
})
</script>

<template>
  <article class="metric" :class="{ 'metric-compact': compact }">
    <span>{{ label }}</span>
    <strong>{{ value }}</strong>
    <em v-if="delta != null" :class="{ down: delta < 0, up: delta > 0 }">较上期 {{ delta > 0 ? "+" : "" }}{{ delta.toFixed(1) }}%</em>
    <em v-else-if="note || $slots.default"><slot>{{ note }}</slot></em>
  </article>
</template>
