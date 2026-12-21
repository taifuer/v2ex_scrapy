<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { Plus, Search, X } from "@lucide/vue"
import { comparisonColors } from "../chartTheme"
import type { SearchOption } from "../types/analytics"
import { matchesSearch, normalizeSearch } from "../utils/search"

const props = withDefaults(defineProps<{
  label: string
  modelValue: string[]
  options: SearchOption[]
  exclude?: string[]
  suggestedValues?: string[]
  max?: number
  loading?: boolean
}>(), {
  exclude: () => [],
  max: 4,
  loading: false,
})

const emit = defineEmits<{ "update:modelValue": [values: string[]] }>()
const root = ref<HTMLElement | null>(null)
const trigger = ref<HTMLButtonElement | null>(null)
const menu = ref<HTMLElement | null>(null)
const input = ref<HTMLInputElement | null>(null)
const query = ref("")
const open = ref(false)
const openUp = ref(false)
const menuMaxHeight = ref(320)
const activeIndex = ref(0)

const optionMap = computed(() => new Map(props.options.map(option => [option.value, option])))
const selectedOptions = computed(() => props.modelValue
  .filter(value => !props.exclude.includes(value))
  .map(value => optionMap.value.get(value) || { value, label: value }))
const availableOptions = computed(() => props.options.filter(option => (
  !props.exclude.includes(option.value) && !props.modelValue.includes(option.value)
)))
const suggestedOptions = computed(() => {
  if (props.suggestedValues === undefined) return availableOptions.value
  const available = new Set(availableOptions.value.map(option => option.value))
  return props.suggestedValues
    .filter((value, index, values) => available.has(value) && values.indexOf(value) === index)
    .map(value => optionMap.value.get(value))
    .filter((option): option is SearchOption => Boolean(option))
})
const showingSuggestions = computed(() => !query.value.trim() && props.suggestedValues !== undefined)
const filteredOptions = computed(() => {
  const needle = normalizeSearch(query.value)
  const matches = needle
    ? availableOptions.value.filter(option => matchesSearch(option, needle, option.meta))
    : suggestedOptions.value
  return matches.slice(0, 100)
})
const atLimit = computed(() => selectedOptions.value.length >= props.max)
const activeDescendant = computed(() => open.value && filteredOptions.value[activeIndex.value]
  ? `comparison-option-${props.label}-${activeIndex.value}`
  : undefined)

watch(filteredOptions, () => {
  activeIndex.value = 0
  if (menu.value) menu.value.querySelector(".comparison-options")?.scrollTo(0, 0)
})
watch(atLimit, value => { if (value) closeOptions() })

function chipStyle(index: number) {
  return { "--comparison-color": comparisonColors[index % comparisonColors.length] }
}

function toggleOptions() {
  if (open.value) {
    closeOptions()
    return
  }
  if (atLimit.value) return
  open.value = true
  query.value = ""
  nextTick(() => {
    positionMenu()
    input.value?.focus({ preventScroll: true })
    requestAnimationFrame(positionMenu)
  })
}

function positionMenu() {
  const anchor = menu.value?.offsetParent
  if (!open.value || !anchor) return
  const rect = anchor.getBoundingClientRect()
  const viewport = window.visualViewport
  const viewportTop = viewport?.offsetTop || 0
  const viewportBottom = viewportTop + (viewport?.height || window.innerHeight)
  const spaceAbove = Math.max(0, rect.top - viewportTop - 8)
  const spaceBelow = Math.max(0, viewportBottom - rect.bottom - 8)
  openUp.value = spaceBelow < 260 && spaceAbove > spaceBelow
  const availableSpace = openUp.value ? spaceAbove : spaceBelow
  menuMaxHeight.value = Math.max(100, Math.min(360, Math.floor(availableSpace - 5)))
}

function addOption(option: SearchOption) {
  if (atLimit.value || props.exclude.includes(option.value) || props.modelValue.includes(option.value)) return
  emit("update:modelValue", [...props.modelValue, option.value].slice(0, props.max))
  closeOptions()
  nextTick(() => trigger.value?.focus())
}

function removeValue(value: string) {
  emit("update:modelValue", props.modelValue.filter(item => item !== value))
}

function closeOptions() {
  open.value = false
  query.value = ""
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault()
    const direction = event.key === "ArrowDown" ? 1 : -1
    activeIndex.value = Math.max(0, Math.min(filteredOptions.value.length - 1, activeIndex.value + direction))
    nextTick(() => menu.value?.querySelector(".active")?.scrollIntoView({ block: "nearest" }))
  } else if (event.key === "Enter") {
    event.preventDefault()
    const option = filteredOptions.value[activeIndex.value]
    if (option) addOption(option)
  } else if (event.key === "Escape") {
    event.preventDefault()
    closeOptions()
    trigger.value?.focus()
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
  <div ref="root" class="comparison-select" :class="{ 'has-selection': selectedOptions.length }" :aria-busy="loading">
    <div class="comparison-selection">
      <span v-for="(option, index) in selectedOptions" :key="option.value" class="comparison-chip" :style="chipStyle(index)">
        <i aria-hidden="true"></i>
        <span>{{ option.label }}</span>
        <button type="button" :aria-label="`移除对比 ${option.label}`" :title="`移除 ${option.label}`" @click="removeValue(option.value)">
          <X :size="16" aria-hidden="true" />
        </button>
      </span>
      <button
        ref="trigger"
        class="comparison-trigger"
        type="button"
        :disabled="atLimit"
        :aria-label="atLimit ? `最多对比 ${max} 项` : '添加对比'"
        :aria-expanded="open"
        @click="toggleOptions"
      >
        <Plus :size="16" aria-hidden="true" />
        <span>{{ loading ? "加载中" : "添加对比" }}</span>
        <small v-if="selectedOptions.length">{{ selectedOptions.length }}/{{ max }}</small>
      </button>
    </div>

    <div v-if="open" ref="menu" class="comparison-menu" :class="{ 'drop-up': openUp }" :style="{ maxHeight: `${menuMaxHeight}px` }">
      <label class="comparison-search">
        <Search :size="16" aria-hidden="true" />
        <input
          ref="input"
          v-model="query"
          type="search"
          role="combobox"
          autocomplete="off"
          :aria-label="`搜索${label}`"
          :aria-expanded="open"
          :aria-controls="`comparison-list-${label}`"
          :aria-activedescendant="activeDescendant"
          placeholder="输入名称搜索全部"
          @keydown="handleKeydown"
        />
      </label>
      <div :id="`comparison-list-${label}`" class="comparison-options" role="listbox" aria-multiselectable="true">
        <button
          v-for="(option, index) in filteredOptions"
          :id="`comparison-option-${label}-${index}`"
          :key="option.value"
          type="button"
          role="option"
          :class="{ active: index === activeIndex }"
          aria-selected="false"
          @mouseenter="activeIndex = index"
          @click="addOption(option)"
        >
          <span><strong>{{ option.label }}</strong><small v-if="option.meta">{{ option.meta }}</small></span>
        </button>
        <span v-if="!filteredOptions.length" class="comparison-empty">{{ showingSuggestions ? "没有更多关联项，可输入名称搜索全部" : "没有可添加的匹配项" }}</span>
        <span v-else-if="showingSuggestions" class="comparison-hint">默认显示关联度最高的候选项，输入可搜索全部</span>
        <span v-else-if="availableOptions.length > filteredOptions.length" class="comparison-hint">继续输入可缩小范围</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* Anchor the popup to the whole trend toolbar, even before the first chip. */
.comparison-select { min-width: 0; max-width: 100%; }
.comparison-selection { display: flex; min-height: 36px; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 6px; }
.comparison-chip { display: inline-flex; max-width: 180px; height: 32px; align-items: center; gap: 6px; border: 1px solid var(--line); border-radius: 5px; background: var(--soft); color: var(--text); padding: 0 5px 0 8px; font-size: 12px; font-weight: 600; }
.comparison-chip > i { width: 8px; height: 8px; flex: 0 0 auto; border-radius: 50%; background: var(--comparison-color); }
.comparison-chip > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.comparison-chip > button { display: inline-grid; width: 22px; height: 22px; flex: 0 0 auto; border: 0; border-radius: 4px; background: transparent; color: var(--muted); padding: 0; place-items: center; }
.comparison-chip > button:hover { background: var(--track); color: var(--ink); }
.comparison-trigger { display: inline-flex; height: 36px; align-items: center; gap: 6px; border: 1px solid var(--control-border); border-radius: 5px; background: var(--surface); color: var(--text); padding: 0 10px; font-size: 12px; font-weight: 600; white-space: nowrap; }
.comparison-trigger:hover:not(:disabled) { border-color: var(--control-hover); background: var(--soft); }
.comparison-trigger:disabled { cursor: default; opacity: 0.6; }
.comparison-trigger small { color: var(--muted); font-size: 11px; font-weight: 500; }
.comparison-menu { position: absolute; z-index: 90; top: calc(100% + 6px); right: 0; display: flex; width: min(340px, calc(100vw - 32px)); min-height: 100px; flex-direction: column; overflow: hidden; border: 1px solid var(--control-border); border-radius: 7px; background: var(--surface); padding: 6px; box-shadow: 0 14px 34px rgba(16, 24, 40, 0.16); }
.comparison-menu.drop-up { top: auto; bottom: calc(100% + 6px); }
.comparison-search { position: relative; display: flex; flex: 0 0 auto; align-items: center; color: var(--muted); }
.comparison-search > svg { position: absolute; left: 10px; pointer-events: none; }
.comparison-search input { width: 100%; height: 38px; border: 1px solid var(--control-border); border-radius: 5px; color: var(--ink); padding: 0 10px 0 32px; font: inherit; font-size: 13px; outline: 0; }
.comparison-search input:focus { border-color: var(--accent); box-shadow: var(--focus-ring); }
.comparison-search input::-webkit-search-cancel-button { display: none; }
.comparison-options { min-height: 0; overflow-y: auto; overscroll-behavior-y: contain; touch-action: pan-y; -webkit-overflow-scrolling: touch; padding-top: 5px; }
.comparison-options > button { display: block; width: 100%; min-height: 42px; touch-action: pan-y; border: 0; border-radius: 5px; background: transparent; color: var(--ink); padding: 7px 9px; text-align: left; }
.comparison-options > button.active { background: var(--selection); }
.comparison-options strong, .comparison-options small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.comparison-options strong { font-size: 13px; }
.comparison-options small { margin-top: 3px; color: var(--muted); font-size: 11px; font-weight: 400; }
.comparison-empty, .comparison-hint { display: block; color: var(--muted); padding: 12px 9px; font-size: 12px; }
.comparison-hint { border-top: 1px solid var(--divider); text-align: center; }
@media (max-width: 680px) {
  .comparison-select.has-selection { width: 100%; }
  .comparison-selection { justify-content: flex-start; }
  .comparison-chip { max-width: calc(50% - 3px); }
  .comparison-trigger { padding-inline: 7px; }
  .comparison-menu { left: 0; width: auto; }
  .comparison-search input { font-size: 16px; }
  .comparison-options > button { min-height: 44px; }
  .comparison-options > button > span { display: flex; align-items: baseline; justify-content: space-between; flex-wrap: wrap; gap: 2px 10px; }
  .comparison-options small { margin-top: 0; font-size: 12px; }
}
</style>
