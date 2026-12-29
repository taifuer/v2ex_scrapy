import { expect, test, type Page } from "@playwright/test"

async function overviewLabels(page: Page) {
  return page.evaluate(async () => {
    const { chartFor } = await import("/src/chartRuntime.ts")
    const chart = chartFor(document.getElementById("overview-trend")!)
    const labels = chart.getZr().storage.getDisplayList()
      .filter((item: any) => ["ChatGPT 兴起", "邀请码启用"].includes(item.style?.text))
      .map((item: any) => {
        const rect = item.getBoundingRect().clone()
        rect.applyTransform(item.getComputedTransform())
        return { name: item.style.text, left: rect.x, right: rect.x + rect.width }
      }).sort((a: any, b: any) => a.left - b.left)
    return { labels, width: chart.getWidth() }
  })
}

test("all-time overview keeps both event labels legible after resizing", async ({ page }) => {
  await page.goto("/")
  await expect(page.locator("#overview-trend canvas")).toBeVisible()
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 900 })
    await expect.poll(async () => {
      const { labels, width } = await overviewLabels(page)
      return labels.length === 2 && labels[0].name === "ChatGPT 兴起" && labels[1].name === "邀请码启用"
        && labels[0].right + 4 <= labels[1].left && labels[1].right <= width
        && width === await page.locator("#overview-trend").evaluate(element => element.clientWidth)
    }).toBe(true)
  }
})

test("renders event markers on a direct first visit without loading the presentation", async ({ page }) => {
  const requested: string[] = []
  page.on("request", request => requested.push(request.url()))
  await page.goto("/?from=2022-01&to=2025-12")
  await expect(page.locator("#overview-trend canvas")).toBeVisible()
  const { labels } = await overviewLabels(page)
  expect(labels.map((label: { name: string }) => label.name)).toContain("邀请码启用")
  expect(requested.some(url => url.includes("presentationCharts"))).toBe(false)
})
