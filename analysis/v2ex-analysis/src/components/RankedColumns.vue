<script setup lang="ts">
import { ref } from "vue"
import RankedEntry from "./RankedEntry.vue"
import { ChevronDown } from "@lucide/vue"
import type { RankedColumn, RankedItem } from "../types/analytics"

defineProps<{ columns: RankedColumn[]; scope?: string }>()
const emit = defineEmits<{ select: [item: RankedItem, column: RankedColumn] }>()
const expandedColumns = ref<Set<string>>(new Set())

function toggleColumn(key: string) {
  const next = new Set(expandedColumns.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expandedColumns.value = next
}
</script>

<template>
  <div class="ranked-columns" :class="`ranked-columns-${columns.length}`">
    <section v-for="column in columns" :key="column.key" class="ranked-column" :data-ranking="column.key" :class="{ expanded: expandedColumns.has(column.key) }">
      <header class="ranked-column-heading"><h3>{{ column.title }}</h3><small v-if="scope" class="data-scope">{{ scope }}</small></header>
      <div v-if="column.groups?.length" class="ranked-column-meta ranked-group-labels">
        <span v-for="group in column.groups" :key="group.key">{{ group.title }}</span>
      </div>
      <p v-else-if="column.subtitle" class="ranked-column-meta ranked-column-subtitle">{{ column.subtitle }}</p>
      <div v-if="column.groups?.length" class="ranked-subcolumns">
        <section v-for="group in column.groups" :key="group.key" class="ranked-subcolumn">
          <div class="ranked-item-grid">
            <RankedEntry v-for="(item, index) in group.items" :key="item.key"
              :item="item" :rank="index + 1" @select="emit('select', item, column)" />
          </div>
          <p v-if="!group.items.length" class="ranked-empty">暂无数据</p>
        </section>
      </div>
      <div v-else class="ranked-item-grid">
        <RankedEntry v-for="(item, index) in column.items" :key="item.key"
          :class="{ 'mobile-ranked-overflow': index >= 10 }"
          :item="item" :rank="index + 1" @select="emit('select', item, column)" />
      </div>
      <p v-if="!column.groups?.length && !column.items.length" class="ranked-empty">暂无数据</p>
      <button
        v-if="!column.groups?.length && column.items.length > 10"
        type="button"
        class="ranked-column-toggle"
        :aria-expanded="expandedColumns.has(column.key)"
        @click="toggleColumn(column.key)"
      >
        {{ expandedColumns.has(column.key) ? "收起至 10 项" : `展开全部 ${column.items.length} 项` }}
        <ChevronDown :size="15" :class="{ expanded: expandedColumns.has(column.key) }" aria-hidden="true" />
      </button>
    </section>
  </div>
</template>
