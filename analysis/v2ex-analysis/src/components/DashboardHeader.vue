<script setup lang="ts">
import BrandMark from "./BrandMark.vue"

type TabItem = { id: string; label: string }

defineProps<{
  activeTab: string
  tabs: TabItem[]
}>()

const emit = defineEmits<{ select: [id: string] }>()
</script>

<template>
  <header class="dashboard-header">
    <div class="dashboard-header-inner">
      <h1 class="dashboard-brand">
        <a class="brand-link" href="./" title="返回首页">
          <BrandMark class="brand-mark" />
          V2EX 看板
        </a>
      </h1>
      <nav class="tab-list" aria-label="分析视图">
        <button
          v-for="tab in tabs"
          :key="tab.id"
          :class="{ active: activeTab === tab.id }"
          :aria-current="activeTab === tab.id ? 'page' : undefined"
          @click="emit('select', tab.id)"
        >
          <span>{{ tab.label }}</span>
        </button>
      </nav>
      <div class="dashboard-tools"><slot name="tools" /></div>
    </div>
  </header>
</template>
