<script setup lang="ts">
import type { TrendMetric } from "../utils/detailTrend"

defineProps<{ title: string; modelValue: TrendMetric }>()
defineEmits<{ "update:modelValue": [value: TrendMetric] }>()
</script>

<template>
  <header class="detail-trend-header">
    <div><h3>{{ title }} 趋势</h3><p><slot /></p></div>
    <div class="detail-trend-controls">
      <div class="segmented compact-segmented" role="group" aria-label="趋势指标">
        <button v-for="(label, key) in { count: '帖子数', share: '帖子占比' }" :key="key" type="button"
          :class="{ active: key === modelValue }" :aria-pressed="key === modelValue" @click="$emit('update:modelValue', key)">{{ label }}</button>
      </div>
      <slot name="comparison" />
    </div>
  </header>
</template>
