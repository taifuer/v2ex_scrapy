<script setup lang="ts">
import { computed } from "vue"
import type { RankedItem } from "../types/analytics"

const props = defineProps<{ item: RankedItem; rank: number }>()
const emit = defineEmits<{ select: [] }>()
const tag = computed(() => props.item.href ? "a" : props.item.clickable === false ? "div" : "button")
const label = computed(() => props.item.label.split(" · "))
</script>

<template>
  <component
    :is="tag"
    class="ranked-item"
    :class="{ active: item.active, 'ranked-item-static': tag === 'div' }"
    :title="item.label + ' · ' + item.value"
    :href="item.href"
    :target="item.href ? '_blank' : undefined"
    :rel="item.href ? 'noreferrer' : undefined"
    :type="tag === 'button' ? 'button' : undefined"
    @click="tag === 'button' && emit('select')"
  >
    <span>{{ rank }}</span>
    <strong>{{ label[0] }}<span v-if="label.length > 1" class="sr-only"> · {{ label.slice(1).join(' · ') }}</span></strong>
    <em>{{ item.value.replace(/ (帖子|评论)$/, '') }}<span v-if="/ (帖子|评论)$/.test(item.value)" class="sr-only">{{ item.value.slice(-2) }}</span></em>
  </component>
</template>
