import { computed, shallowRef, watch } from "vue"
import { getJson } from "./dataClient"
import { nodeChange, summarizeRelations, type History } from "../utils/rangeRelations"

export function useRangeRelations(
  file: () => string | undefined,
  range: () => { start: string; end: string; complete: string; yearly: boolean },
  chartReady: () => Promise<unknown>,
) {
  const history = shallowRef<History>()
  const failed = shallowRef(false)
  const attempt = shallowRef(0)
  watch([file, attempt], async ([path], _, onCleanup) => {
    history.value = undefined
    failed.value = false
    if (!path) return
    const controller = new AbortController()
    onCleanup(() => controller.abort())
    try {
      // Keep the below-fold shard off the critical path of the trend chart.
      await chartReady()
      if (controller.signal.aborted) return
      const result = await getJson<History>(path, { signal: controller.signal })
      if (!controller.signal.aborted) history.value = result
    } catch {
      if (!controller.signal.aborted) failed.value = true
    }
  }, { immediate: true })
  const summary = computed(() => {
    const { start, end } = range()
    return history.value && summarizeRelations(history.value, start, end)
  })
  const change = computed(() => {
    const { start, end, complete, yearly } = range()
    return history.value && nodeChange(history.value, start, end < complete ? end : complete, yearly)
  })
  return { summary, change, failed, retry: () => { attempt.value++ } }
}
