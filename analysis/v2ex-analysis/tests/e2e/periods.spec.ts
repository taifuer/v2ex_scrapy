import { expect, test, type Page } from "@playwright/test"
import { readFileSync } from "node:fs"
import { activityGrid, weekdayCounts } from "../../src/utils/activity"
import { hasComparison, momentumRankings, previousWindow, shiftMonth } from "../../src/utils/periodAnalysis"

test("rejects incomplete comparisons and includes fading topics", () => {
  const periods = Array.from({ length: 24 }, (_, i) => shiftMonth("2024-01", i))
  const rows = periods.map(period => ({ period }))
  expect(previousWindow(rows, rows.slice(11))).toEqual([])
  expect(previousWindow(rows, rows.slice(12))).toEqual(rows.slice(0, 12))
  const totals = Object.fromEntries(periods.map(month => [month, 100]))
  expect(hasComparison(totals, "2025-11")).toBe(false)
  const ranks = momentumRankings([
    ["2024-02", "old", 25], ["2025-02", "new", 30], ["2025-02", "small", 5],
    ["2024-04", "flat", 22], ["2025-04", "flat", 22],
  ], totals, "2025-12")
  expect(ranks.rising.map(r => r.key)).toEqual(["new"])
  expect(ranks.falling.map(r => r.key)).toEqual(["old"])
})

async function top(page: Page, id: string) {
  await expect(page.locator("#" + id + " canvas").first()).toBeVisible()
  return page.evaluate(async key => {
    const { chartFor } = await import("/src/chartRuntime.ts")
    const chart = chartFor(document.getElementById(key)!)
    const entry = chart.getOption().series[0].data[0].value
    return [entry[3], entry[2]]
  }, id)
}

test("annual heatmaps honor a single selected month", async ({ page }) => {
  const month = "2026-11"
  const query = "&from=" + month + "&to=" + month + "&grain=year"
  const data = (file: string) => JSON.parse(readFileSync("public/dynamic-" + file + ".json", "utf8"))
  const keyword = data("content-evolution-2026").rows.find((row: any[]) => row[0] === month && row[9] === 1)
  const member = data("community").rank_rows.find((row: any[]) => row[1] === month && row[2] === "topics" && row[3] === 1)
  await page.goto("/?tab=content&view=content-evolution" + query)
  expect(await top(page, "content-hotspot-heatmap")).toEqual([keyword[1], keyword[2]])
  await page.goto("/?tab=community" + query)
  expect(await top(page, "member-evolution")).toEqual([member[4], member[5]])
  const window = data("member-ranges-2026").topics["2026-10:2026-11"]
  await page.goto("/?tab=community&from=2026-10&to=2026-11&grain=year")
  expect(await top(page, "member-evolution")).toEqual(window[0][0])
})

test("no baseline is distinct from zero and activity shards do not block the overview", async ({ page }) => {
  let release!: () => void
  const hold = new Promise<void>(resolve => { release = resolve })
  await page.route("**/dynamic-overview-activity.json*", async route => { await hold; await route.continue() })
  try {
    await page.goto("/?from=2016-12&to=2026-11", { waitUntil: "domcontentloaded" })
    await expect(page.locator("#overview-trend canvas")).toBeVisible()
    await expect(page.locator(".metric-grid")).not.toContainText("较上期")
    await expect(page.locator(".month-change")).toHaveCount(0)
    const charts = await page.locator(".overview-metric-chart").evaluateAll(els => els.map(el => el.getBoundingClientRect().top))
    if (page.viewportSize()!.width > 940) expect(charts[0]).toBe(charts[1])
  } finally { release() }
  await expect(page.locator("#activity-heatmap canvas").first()).toBeVisible()
})

test("renders missing lifecycle samples as unavailable", async ({ page }) => {
  await page.route("**/dynamic-lifecycle.json*", async route => {
    const response = await route.fetch()
    const data = await response.json()
    data.metadata.first_reply_complete_through = "2026-10"
    await route.fulfill({ response, json: data })
  })
  await page.goto("/?tab=content&view=lifecycle&from=2026-11&to=2026-11")
  await expect(page.locator(".metric strong")).toHaveText(Array(5).fill("--"))
  await expect(page.locator("#post-response-intensity canvas")).toBeVisible()
})

test("hourly activity uses calendar days, weekday totals and the selected range", () => {
  expect(weekdayCounts(["2024-02"])).toEqual([4, 4, 4, 5, 4, 4, 4])
  expect(weekdayCounts(["2024-02"], "2024-02-04T23:59:59+08:00")).toEqual([0, 0, 0, 1, 1, 1, 1])
  for (const metric of ["comments", "topics"] as const) {
    const grid = activityGrid([
      ["2024-02", 3, 10, 10, 30], ["2024-02", 3, 13, 15, 20],
      ["2024-02", 5, 10, 75, 150], ["2024-01", 3, 10, 99, 900],
    ], ["2024-02"], metric)
    const tooltip = grid.tooltip({ value: grid.data[3 * 24 + 10] })
    const hours: [number, number][] = Array.from({ length: 168 }, () => [0, 0])
    hours[3 * 24 + 10] = [10, 30]
    hours[3 * 24 + 13] = [15, 20]
    hours[5 * 24 + 10] = [75, 150]
    const summary = activityGrid([["2024-02", 3, 10, 99, 900]], ["2024-02"], metric, undefined, hours)
    expect(summary.data).toEqual(grid.data)
    expect(summary.tooltip({ value: summary.data[3 * 24 + 10] })).toBe(tooltip)
    expect(tooltip).toContain("周四 10:00–11:00")
    expect(tooltip).toContain(metric === "comments" ? "6 条" : "2 帖")
    expect(tooltip).toContain(metric === "comments" ? "60.00%" : "40.00%")
    expect(tooltip).toContain(metric === "comments" ? "15.00%" : "10.00%")
    expect(grid.tooltip({ value: grid.data[0] })).toContain("无样本")
  }
})
