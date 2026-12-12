export function normalizeSearch(value: string) {
  return value.normalize("NFKC").trim().replace(/\s+/g, " ").replace(/[‐‑‒–—−]/g, "-").toLocaleLowerCase("zh-CN")
}

export function matchesSearch(
  item: { label: string; value: string; aliases?: string[] },
  needle: string,
  meta?: string,
) {
  return normalizeSearch(item.label).includes(needle)
    || (item.value !== item.label && normalizeSearch(item.value).includes(needle))
    || item.aliases?.some(alias => alias.includes(needle))
    || Boolean(meta && normalizeSearch(meta).includes(needle))
}
