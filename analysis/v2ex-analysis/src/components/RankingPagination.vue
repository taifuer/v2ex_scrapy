<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue"
import { ChevronLeft, ChevronRight } from "@lucide/vue"
import { paginationItems } from "../utils/pagination"

const props = defineProps<{
  modelValue: number
  pageCount: number
  label: string
  summary: string
}>()
const emit = defineEmits<{ "update:modelValue": [page: number] }>()

const nav = ref<HTMLElement>()
const capacity = ref(5)
const items = computed(() => paginationItems(props.modelValue, props.pageCount, capacity.value))
let observer: ResizeObserver | undefined

onMounted(() => {
  observer = new ResizeObserver(([entry]) => {
    // Count full-size buttons and gaps in the available row, reserving both arrows.
    capacity.value = Math.floor((entry.contentRect.width + 4) / 40) - 2
  })
  observer.observe(nav.value!)
})
onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <footer class="ranking-pagination">
    <span>{{ summary }} · 第 {{ modelValue }} / {{ pageCount }} 页</span>
    <nav ref="nav" :aria-label="label">
      <button class="pagination-arrow" type="button" aria-label="上一页" title="上一页"
        :disabled="modelValue <= 1" @click="emit('update:modelValue', modelValue - 1)">
        <ChevronLeft :size="18" aria-hidden="true" />
      </button>
      <template v-for="item in items" :key="item">
        <button v-if="typeof item === 'number'" type="button" class="pagination-number"
          :aria-current="item === modelValue ? 'page' : undefined" :class="{ active: item === modelValue }"
          @click="emit('update:modelValue', item)">{{ item }}</button>
        <span v-else class="pagination-gap" aria-hidden="true">…</span>
      </template>
      <button class="pagination-arrow" type="button" aria-label="下一页" title="下一页"
        :disabled="modelValue >= pageCount" @click="emit('update:modelValue', modelValue + 1)">
        <ChevronRight :size="18" aria-hidden="true" />
      </button>
    </nav>
  </footer>
</template>
