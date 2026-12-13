import { expect, test } from "@playwright/test"
import { describeChart } from "../../src/utils/chartAccessibility"
import { trendTable } from "../../src/utils/trendTable"
import { formatPostShare } from "../../src/utils/format"

test("distinguishes rare mentions, no matches, and no sample", () => {
  expect([0.005, 0, null].map(formatPostShare)).toEqual(["<0.01%", "0.00%", "无样本"])
})

test("chart descriptions do not read raw heatmap tuples or long decimals", () => {
  const description = describeChart({
    xAxis: { data: ["2025-01", "2025-02"] },
    series: [{ name: "帖子", type: "heatmap", data: [[0, 1, 0.123456789]] }],
  })
  expect(description).toContain("2025-01 至 2025-02")
  expect(description).toContain("帖子")
  expect(description).not.toContain("0.123456789")
  expect(description).not.toContain("[0,1")
})
test("keeps missing values distinct from zero in the trend table", () => {
  expect(trendTable(undefined)).toEqual({ columns: [], rows: [] })
  expect(trendTable({ xAxis: [{ data: ["2024-01", "2024-02"] }], series: [
    { type: "line", name: "AI", data: [0, { value: 2 }] },
    { type: "line", name: "Python", data: [null, 3] },
  ] })).toEqual({ columns: ["AI", "Python"], rows: [
    { period: "2024-02", values: [2, 3] }, { period: "2024-01", values: [0, null] },
  ] })
})

test("fills an open table when the chart runtime arrives late", async ({ page }) => {
  const errors: string[] = []
  page.on("pageerror", error => errors.push(error.message))
  let release!: () => void
  const pending = new Promise<void>(resolve => { release = resolve })
  await page.route("**/src/chartRuntime.ts*", async route => {
    await pending
    await route.continue()
  })
  await page.goto("/?tab=content&view=topic-detail&tag=AI&from=2024-01&to=2025-12", { waitUntil: "domcontentloaded" })
  try {
    await page.locator(".trend-data summary").click()
    await expect(page.locator("#topic-detail-trend canvas")).toHaveCount(0)
  } finally {
    release()
  }
  await expect(page.locator(".trend-data tbody tr")).toHaveCount(24)
  expect(errors).toEqual([])
})

for (const [view, key, label] of [
  ["topic-detail", "tag", "搜索对比话题"],
  ["content-detail", "term", "搜索对比关键词"],
]) {
  test(`keeps mobile filters stable and both comparison menus toolbar-wide in ${view}`, async ({ page }) => {
    test.skip(page.viewportSize()!.width > 680)
    await page.goto(`/?tab=content&view=${view}&${key}=AI`)
    const summary = page.locator(".mobile-filter-summary")
    const offsets = () => summary.evaluate(el => [...el.querySelectorAll("strong, svg")].map(child => {
      const box = child.getBoundingClientRect()
      return Math.round(box.y + box.height / 2 - el.getBoundingClientRect().y)
    }))
    const closed = await offsets()
    await summary.tap()
    await expect(summary).toHaveAttribute("aria-expanded", "true")
    expect(await offsets()).toEqual(closed)
    await summary.tap()
    const toolbar = page.locator(".detail-trend-controls")
    const menu = page.locator(".comparison-menu")
    for (let i = 0; i < 2; i++) {
      await toolbar.locator(".comparison-trigger").tap()
      await expect(menu.getByRole("combobox", { name: label })).toBeVisible()
      const anchor = (await toolbar.boundingBox())!
      const popup = (await menu.boundingBox())!
      expect(popup.x).toBeCloseTo(anchor.x, 0)
      expect(popup.width).toBeCloseTo(anchor.width, 0)
      expect(popup.y >= anchor.y + anchor.height || popup.y + popup.height <= anchor.y).toBeTruthy()
      await menu.getByRole("option").first().tap()
      await expect(menu).toHaveCount(0)
      await expect(toolbar.locator(".comparison-chip")).toHaveCount(i + 1)
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width)
  })

  test(`refreshes the open table with comparisons and grain in ${view}`, async ({ page }) => {
    await page.goto(`/?tab=content&view=${view}&${key}=AI&from=2024-01&to=2025-12`)
    const table = page.locator(".trend-data")
    await table.locator("summary").click()
    await expect(table.locator("tbody tr")).toHaveCount(24)
    await page.getByRole("button", { name: "添加对比", exact: true }).click()
    await page.getByRole("combobox", { name: label }).fill("Python")
    await page.getByRole("option", { name: /^Python(?:\s|$)/ }).click()
    await expect(table.locator("thead th")).toHaveText(["时间", "AI", "Python"])
    const mobileFilters = page.locator(".mobile-filter-summary")
    if (await mobileFilters.isVisible()) await mobileFilters.click()
    await page.getByRole("button", { name: "年", exact: true }).click()
    await expect(table.locator("tbody tr")).toHaveCount(2)
    await page.getByRole("button", { name: "移除对比 Python", exact: true }).click()
    await expect(table.locator("thead th")).toHaveText(["时间", "AI"])
  })
}

for (const keyword of [false, true]) {
  const view = keyword ? "content-detail" : "topic-detail"
  test(`uses the selected months and correct denominator for count and share in ${view}`, async ({ page }) => {
    const key = keyword ? "term" : "tag"
    const names = keyword ? ["裁员", "失业"] : ["AI", "Python"]
    const json = async (name: string) => (await page.request.get(`/dynamic-${name}.json`)).json()
    const inRange = (month: string) => month >= "2024-11" && month <= "2025-07" && month.startsWith("2025")
    const index = await json(keyword ? "content-hotspots-index" : "tag-detail-index")
    const entries = keyword ? index.terms : index.tags
    const totals: [string, number][] = keyword ? Object.entries(index.period_totals)
      : (await json("overview")).periods.map((p: { period: string; topic_count: number }) => [p.period, p.topic_count])
    const total = totals.reduce((sum, [month, n]) => sum + (inRange(month) ? n : 0), 0)
    const counts: number[] = []
    for (const name of names) {
      const shard = await json(`${keyword ? "content-term-details" : "tag-details"}-${entries[name].bucket}`)
      counts.push(shard.details[name].rows.reduce((sum: number, [month, , n]: [string, string, number]) =>
        sum + (inRange(month) ? n : 0), 0))
    }
    await page.goto(`/?tab=content&view=${view}&${key}=${names[0]}&${key}Compare=${names[1]}&grain=year&from=2024-11&to=2025-07&trendMetric=invalid`)
    const metrics = page.getByRole("group", { name: "趋势指标" })
    const table = page.locator(".trend-data")
    const row = table.getByRole("row").filter({ has: page.getByRole("button", { name: "2025 代表帖子", exact: true }) })
    await table.locator("summary").click()
    await expect(metrics.getByRole("button", { name: "帖子数", exact: true })).toHaveAttribute("aria-pressed", "true")
    await expect(page).not.toHaveURL(/trendMetric=/)
    await expect(row.locator("td")).toHaveText(counts.map(n => n.toLocaleString("zh-CN")))
    const newData: string[] = []
    page.on("request", req => { if (req.url().includes("/dynamic-")) newData.push(req.url()) })
    await metrics.getByRole("button", { name: "帖子占比", exact: true }).click()
    await expect(row.locator("td")).toHaveText(counts.map(n => `${(n / total * 100).toFixed(2)}%`))
    await expect(page).toHaveURL(/trendMetric=share/)
    expect(newData).toEqual([])
    const chart = page.locator(keyword ? "#content-term-trend" : "#topic-detail-trend")
    await chart.scrollIntoViewIfNeeded()
    const point = await chart.evaluate(async el => {
      const path = "/src/chartRuntime.ts"
      const instance = (await import(path)).chartFor(el)
      const opt = instance.getOption()
      const i = opt.xAxis[0].data.indexOf("2025")
      const value = opt.series[0].data[i].value
      const [x, y] = instance.convertToPixel({ seriesIndex: 0 }, ["2025", value])
      const box = el.getBoundingClientRect()
      return { x: box.left + x, y: box.top + y, value }
    })
    expect(point.value).toBeCloseTo(counts[0] / total * 100, 9)
    await page.mouse.move(point.x, point.y)
    const tooltip = chart.locator(".chart-tooltip")
    await expect(tooltip).toContainText(`2025（1–7 月） · 基数 ${total.toLocaleString("zh-CN")} 帖`)
    await expect(tooltip).toContainText(`${counts[0].toLocaleString("zh-CN")} 帖`)
    await page.mouse.click(point.x, point.y)
    await expect(page).toHaveURL(new RegExp(`${keyword ? "contentPeriod" : "topicPeriod"}=2025`))
    await page.reload()
    await expect(metrics.getByRole("button", { name: "帖子占比", exact: true })).toHaveAttribute("aria-pressed", "true")
    await expect(page.getByLabel("代表帖子时间")).toHaveValue("2025")
    await metrics.getByRole("button", { name: "帖子数", exact: true }).click()
    await expect(page).not.toHaveURL(/trendMetric=/)
    await expect(page.getByLabel("代表帖子时间")).toHaveValue("2025")
    await expect(page.getByRole("button", { name: `移除对比 ${names[1]}`, exact: true })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  })
}

for (const [view, entity, parameter, periodKey] of [
  ["topic-detail", "AI", "tag", "topicPeriod"],
  ["content-detail", "AI", "term", "contentPeriod"],
  ["node-detail", "qna", "node", "nodePeriod"],
]) {
  test(`offers keyboard period selection in ${view}`, async ({ page }) => {
    await page.goto(`/?tab=content&view=${view}&${parameter}=${entity}&from=2024-01&to=2025-12&grain=month`)
    const disclosure = page.locator(".trend-data")
    await expect(disclosure).toBeVisible()
    await expect(disclosure.locator("table")).toHaveCount(0)
    await disclosure.locator("summary").focus()
    await page.keyboard.press("Enter")
    await expect(disclosure.locator("tbody tr")).toHaveCount(24)
    const period = disclosure.getByRole("button", { name: "2025-12 代表帖子", exact: true })
    await period.focus()
    await page.keyboard.press("Enter")
    await expect(page).toHaveURL(new RegExp(`${periodKey}=2025-12`))
    await expect(period).toHaveAttribute("aria-pressed", "true")
    await page.keyboard.press("Enter")
    await expect(page).not.toHaveURL(new RegExp(`${periodKey}=`))
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  })
}
