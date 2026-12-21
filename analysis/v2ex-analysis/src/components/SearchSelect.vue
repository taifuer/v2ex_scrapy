<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { ChevronDown, FileText, Network, Search, Tag, UserRound } from "@lucide/vue"
import type { SearchOption } from "../types/analytics"
import { matchesSearch, normalizeSearch } from "../utils/search"

const props = withDefaults(defineProps<{
  label: string
  modelValue: string
  options: SearchOption[]
  placeholder?: string
  icon?: "tag" | "term" | "user" | "node"
  hideLabel?: boolean
}>(), {
  placeholder: "输入关键词搜索",
  icon: "tag",
  hideLabel: false,
})

const emit = defineEmits<{ "update:modelValue": [value: string] }>()
const root = ref<HTMLElement | null>(null)
const input = ref<HTMLInputElement | null>(null)
const query = ref("")
const open = ref(false)
const openUp = ref(false)
const menuMaxHeight = ref(320)
const activeIndex = ref(0)
const selectedOption = computed(() => props.options.find((option) => option.value === props.modelValue))
const normalizedQuery = computed(() => normalizeSearch(query.value))
const filteredOptions = computed(() => {
  const needle = normalizedQuery.value
  const matches = needle
    ? props.options.filter(option => matchesSearch(option, needle, option.meta))
    : props.options
  return matches.slice(0, 100)
})
const activeDescendant = computed(() => open.value && filteredOptions.value[activeIndex.value]
  ? `search-option-${props.label}-${activeIndex.value}`
  : undefined)

watch(() => props.modelValue, () => {
  if (!open.value) query.value = selectedOption.value?.label || ""
}, { immediate: true })
watch(filteredOptions, () => { activeIndex.value = 0 })

function showOptions() {
  open.value = true
  query.value = ""
  activeIndex.value = Math.max(0, filteredOptions.value.findIndex((option) => option.value === props.modelValue))
  nextTick(() => {
    input.value?.select()
    positionMenu()
    requestAnimationFrame(positionMenu)
    revealActiveOption()
  })
}

function positionMenu() {
  if (!open.value || !input.value) return
  const rect = input.value.getBoundingClientRect()
  const viewport = window.visualViewport
  const viewportTop = viewport?.offsetTop || 0
  const viewportBottom = viewportTop + (viewport?.height || window.innerHeight)
  const spaceAbove = Math.max(0, rect.top - viewportTop - 8)
  const spaceBelow = Math.max(0, viewportBottom - rect.bottom - 8)
  openUp.value = spaceBelow < 240 && spaceAbove > spaceBelow
  const availableSpace = openUp.value ? spaceAbove : spaceBelow
  menuMaxHeight.value = Math.max(80, Math.min(320, Math.floor(availableSpace - 5)))
}

function selectOption(option: SearchOption) {
  emit("update:modelValue", option.value)
  query.value = option.label
  open.value = false
}

function closeOptions() {
  open.value = false
  query.value = selectedOption.value?.label || ""
}

function revealActiveOption() {
  const menu = root.value?.querySelector<HTMLElement>('[role="listbox"]')
  const option = menu?.querySelector<HTMLElement>('[role="option"].active')
  if (!menu || !option) return
  const visible = menu.getBoundingClientRect()
  const selected = option.getBoundingClientRect()
  if (selected.top < visible.top) menu.scrollTop -= visible.top - selected.top
  else if (selected.bottom > visible.bottom) menu.scrollTop += selected.bottom - visible.bottom
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault()
    if (!open.value) showOptions()
    const direction = event.key === "ArrowDown" ? 1 : -1
    activeIndex.value = Math.max(0, Math.min(filteredOptions.value.length - 1, activeIndex.value + direction))
    nextTick(revealActiveOption)
  } else if (event.key === "Enter" && open.value) {
    event.preventDefault()
    const option = filteredOptions.value[activeIndex.value]
    if (option) selectOption(option)
  } else if (event.key === "Escape") {
    event.preventDefault()
    closeOptions()
  }
}

function handleOutside(event: PointerEvent) {
  if (!root.value?.contains(event.target as Node)) closeOptions()
}

onMounted(() => {
  document.addEventListener("pointerdown", handleOutside)
  window.addEventListener("resize", positionMenu)
  window.visualViewport?.addEventListener("resize", positionMenu)
  window.visualViewport?.addEventListener("scroll", positionMenu)
})
onBeforeUnmount(() => {
  document.removeEventListener("pointerdown", handleOutside)
  window.removeEventListener("resize", positionMenu)
  window.visualViewport?.removeEventListener("resize", positionMenu)
  window.visualViewport?.removeEventListener("scroll", positionMenu)
})
</script>

<template>
  <div ref="root" class="search-select-control">
    <span v-if="!hideLabel" class="period-select-label">{{ label }}</span>
    <span class="search-select-shell">
      <Tag v-if="icon === 'tag'" :size="16" aria-hidden="true" />
      <FileText v-else-if="icon === 'term'" :size="16" aria-hidden="true" />
      <UserRound v-else-if="icon === 'user'" :size="16" aria-hidden="true" />
      <Network v-else :size="16" aria-hidden="true" />
      <input
        ref="input"
        v-model="query"
        type="search"
        role="combobox"
        autocomplete="off"
        :aria-label="label"
        :aria-expanded="open"
        :aria-controls="`search-list-${label}`"
        :aria-activedescendant="activeDescendant"
        :placeholder="placeholder"
        @focus="showOptions"
        @input="open = true"
        @keydown="handleKeydown"
      />
      <Search v-if="open" class="search-select-chevron" :size="16" aria-hidden="true" />
      <ChevronDown v-else class="search-select-chevron" :size="16" aria-hidden="true" />
      <span
        v-if="open"
        :id="`search-list-${label}`"
        class="search-select-menu"
        :class="{ 'drop-up': openUp }"
        :style="{ maxHeight: `${menuMaxHeight}px` }"
        role="listbox"
      >
        <button
          v-for="(option, index) in filteredOptions"
          :id="`search-option-${label}-${index}`"
          :key="option.value"
          type="button"
          role="option"
          :class="{ active: index === activeIndex, selected: option.value === modelValue }"
          :aria-selected="option.value === modelValue"
          @mouseenter="activeIndex = index"
          @click="selectOption(option)"
        >
          <span><strong>{{ option.label }}</strong><small v-if="option.meta">{{ option.meta }}</small></span>
        </button>
        <span v-if="!filteredOptions.length" class="search-select-empty">没有匹配项</span>
        <span v-else-if="options.length > filteredOptions.length" class="search-select-hint">继续输入可缩小范围</span>
      </span>
    </span>
  </div>
</template>
