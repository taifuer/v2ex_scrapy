import type { PaginationItem } from "../types/analytics"

export function paginationItems(current: number, total: number, capacity: number): PaginationItem[] {
  const limit = Math.max(5, Math.min(10, capacity))
  const range = (first: number, size: number) => Array.from({ length: size }, (_, index) => first + index)
  if (total <= limit) return range(1, total)

  // Keep the first and last pages reachable, with a symmetric window in the middle.
  const radius = Math.floor((limit - 5) / 2)
  const edgeCount = 3 + radius * 2
  if (current <= radius + 3) return [...range(1, edgeCount), "gap-end", total]
  if (current >= total - radius - 2) return [1, "gap-start", ...range(total - edgeCount + 1, edgeCount)]
  return [1, "gap-start", ...range(current - radius, 2 * radius + 1), "gap-end", total]
}
