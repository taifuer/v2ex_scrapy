<script setup lang="ts">
import { ref, watch } from "vue"
import { navigateSubtabs } from "./subtabKeys"

type SubtabItem = { id: string; label: string }
type SubtabGroup = { id: string; label?: string; items: SubtabItem[] }

const props = defineProps<{
  active: string
  groups: SubtabGroup[]
  label: string
}>()

const emit = defineEmits<{ select: [id: string] }>()
const nav = ref<HTMLElement | null>(null)
watch(() => props.active, () => {
  if (nav.value && nav.value.scrollWidth > nav.value.clientWidth) {
    nav.value.querySelector("[aria-selected='true']")?.scrollIntoView({ block: "nearest", inline: "nearest" })
  }
}, { flush: "post" })
</script>

<template>
  <div class="subtab-scroll-shell">
    <nav ref="nav" class="subtab-list grouped-subtab-list" :aria-label="label" role="tablist" @keydown="navigateSubtabs">
      <div v-for="group in groups" :key="group.id" class="subtab-group" role="none">
        <span v-if="group.label" class="subtab-group-label" aria-hidden="true">{{ group.label }}</span>
        <button
          v-for="item in group.items"
          :key="item.id"
          type="button"
          role="tab"
          :id="`subtab-${item.id}`"
          aria-controls="dashboard-view"
          :tabindex="active === item.id ? 0 : -1"
          :class="{ active: active === item.id }"
          :aria-label="group.label ? `${group.label}${item.label}` : item.label"
          :aria-selected="active === item.id"
          @click="emit('select', item.id)"
        >{{ item.label }}</button>
      </div>
    </nav>
  </div>
</template>
