import { expect, test } from "@playwright/test"

test("a late engagement error cannot replace the cached overview", async ({ page }) => {
  let release!: () => void
  const held = new Promise<void>(resolve => { release = resolve })
  let responses = 0
  await page.route("**/dynamic-engagement.json*", async route => {
    await held
    await route.fulfill({ status: 503, body: "offline" })
    responses++
  })
  await page.goto("/")
  const chart = page.locator("#overview-trend canvas").first()
  await expect(chart).toBeVisible()
  const nav = page.getByRole("navigation", { name: "分析视图" })
  const started = page.waitForRequest("**/dynamic-engagement.json*")
  await nav.getByRole("button", { name: "互动" }).click()
  await started
  try {
    await nav.getByRole("button", { name: "概览" }).click()
    await expect(chart).toBeVisible()
  } finally { release() }
  await expect.poll(() => responses).toBe(2)
  await page.waitForLoadState("networkidle")
  await expect(chart).toBeVisible()
  await expect(page.getByRole("button", { name: "刷新", exact: true })).toHaveCount(0)
})

test("catalog and close buttons retain their native Enter action in search", async ({ page }) => {
  await page.goto("/")
  const open = page.getByRole("button", { name: "全局搜索", exact: true })
  await open.click()
  await expect(page.getByRole("dialog").getByRole("option").first()).toBeVisible()
  await page.getByRole("button", { name: "关闭全局搜索" }).press("Enter")
  await expect(page.getByRole("dialog")).toHaveCount(0)
  expect(new URL(page.url()).searchParams.get("tag")).toBeNull()
  await open.click()
  await page.getByRole("button", { name: "查看所有收录话题、关键词和节点" }).press("Enter")
  await expect(page).toHaveURL(/about=catalog/)
  await expect(page.getByRole("main").getByRole("navigation", { name: "分析视图" })).toHaveCount(0)
})

test("keyboard navigation selects and labels the corresponding dashboard panel", async ({ page }) => {
  await page.goto("/?tab=content")
  const first = page.getByRole("tab", { name: "话题演变" })
  await first.press("ArrowRight")
  const detail = page.getByRole("tab", { name: "话题详情" })
  await expect(detail).toBeFocused()
  await expect(page.getByRole("tabpanel", { name: "话题详情" })).toBeVisible()
  await detail.press("Home")
  await expect(first).toBeFocused()
  await expect(first).toHaveAttribute("aria-selected", "true")
})

for (const [view, period, failedPeriod] of [
  ["month", "2025-09", "2025-09"], ["month", "2025-09", "2024-09"],
  ["year", "2025", "2025"], ["year", "2025", "2024"],
]) {
  test(`retries ${view} data including ${failedPeriod} without false empty results`, async ({ page }) => {
    let unavailable = true
    let requests = 0
    const kind = view === "month" ? "monthly" : "annual"
    await page.route(`**/dynamic-${kind}-ranking-${failedPeriod}.json*`, route => {
      requests++
      return unavailable ? route.fulfill({ status: 503, body: "unavailable" }) : route.continue()
    })
    await page.goto(`/?tab=overview&overview=${view}&period=${period}`)
    const retry = page.getByRole("button", { name: "刷新", exact: true })
    if (failedPeriod !== period) {
      await expect(page.locator(".monthly-metrics")).toBeVisible()
      const authors = page.locator(".monthly-metrics .metric").filter({ hasText: "发帖用户" })
      await expect(authors).toContainText("同比")
      expect(requests).toBe(0)
      await expect(retry).toHaveCount(0)
      return
    }
    await expect(retry).toBeVisible()
    const before = requests
    await retry.click()
    await expect.poll(() => requests).toBeGreaterThan(before)
    await expect(retry).toBeVisible()
    await expect(page.locator(".monthly-metrics")).toHaveCount(0)
    unavailable = false
    await retry.click()
    await expect(page.locator(".monthly-metrics")).toBeVisible()
    await expect(page.locator(".monthly-posts .content-list-row").first()).toBeVisible()
    await expect(retry).toHaveCount(0)
    await expect(page.locator(".monthly-metrics .metric").filter({ hasText: "发帖用户" }).locator("strong")).not.toHaveText("0")
  })
}

test("round trips C# and comparison names through URL validation", async ({ page }) => {
  await page.goto("/?tab=content&view=content-detail&term=C%23&termCompare=C%2B%2B")
  await expect(page.locator("#content-term-trend canvas").first()).toBeVisible()
  expect(new URL(page.url()).searchParams.get("term")).toBe("C#")
  expect(new URL(page.url()).searchParams.getAll("termCompare")).toContain("C++")
  await page.reload()
  await expect(page.locator("#content-term-trend canvas").first()).toBeVisible()
  expect(new URL(page.url()).searchParams.get("term")).toBe("C#")
})

test("keeps narrow-screen section links on one scrollable row", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 740 })
  await page.goto("/?tab=content&view=content-evolution")
  const nav = page.getByRole("navigation", { name: "当前页面区域" })
  await expect(nav).toBeVisible()
  const positions = await nav.locator("a").evaluateAll(links => links.map(link => ({
    top: link.getBoundingClientRect().top, height: link.getBoundingClientRect().height,
  })))
  expect(new Set(positions.map(item => Math.round(item.top))).size).toBe(1)
  expect(positions.every(item => item.height >= 40)).toBe(true)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true)
  await nav.locator("a").last().click()
  await expect(nav.locator("a").last()).toHaveAttribute("aria-current", "location")
})

for (const [type, query] of [["term", "content-detail&term=AI"], ["tag", "topic-detail&tag=AI"]]) {
  test(`retries ${type} relations without replacing the trend or displaying stale counts`, async ({ page }) => {
    const route = `**/dynamic-relations-${type}-*.json*`
    await page.route(route, request => request.fulfill({ status: 503 }))
    await page.goto(`/?tab=content&view=${query}`, { waitUntil: "domcontentloaded" })
    const retry = page.locator(".inline-load-error").filter({ hasText: "区间关联数据加载失败" })
    await expect(retry).toBeVisible()
    await expect(page.locator(".topic-detail-scope-note")).toHaveCount(0)
    await expect(page.locator("#content-term-trend canvas, #topic-detail-trend canvas").first()).toBeVisible()
    await page.unroute(route)
    await retry.getByRole("button", { name: "重试" }).click()
    await expect(page.locator(".topic-detail-scope-note")).toContainText("区间关联")
  })
}

test("starts the chart runtime while keyword details are still loading", async ({ page }) => {
  let release!: () => void
  const held = new Promise<void>(resolve => { release = resolve })
  let runtimeRequested = false
  page.on("request", request => {
    if (request.url().includes("/src/chartRuntime.ts")) runtimeRequested = true
  })
  await page.route("**/dynamic-content-term-details-*.json*", async route => {
    await held
    await route.continue()
  })
  try {
    await page.goto("/?tab=content&view=content-detail&term=AI", { waitUntil: "domcontentloaded" })
    await expect(page.locator("#content-term-detail .loading-spinner")).toBeVisible()
    await expect.poll(() => runtimeRequested).toBe(true)
  } finally {
    release()
  }
  await expect(page.locator("#content-term-trend canvas").first()).toBeVisible()
})

for (const [name, path, pattern, panel] of [
  ["keyword", "/?tab=content&view=content-detail&term=AI", "dynamic-content-period-comments-", ".entity-representative-comments"],
  ["topic", "/?tab=content&view=topic-detail&tag=AI", "dynamic-tag-period-comments-", ".entity-representative-comments"],
  ["node", "/?tab=content&view=node-detail&node=qna", "dynamic-node-period-comments-", ".entity-representative-comments"],
  ["member", "/?tab=community&community=member-detail&member=Livid", "dynamic-member-comments-", ".member-profile-comments"],
]) {
  test(`retries ${name} comments in place without treating failures as empty data`, async ({ page }) => {
    let unavailable = true
    const errors: string[] = []
    page.on("pageerror", error => errors.push(error.message))
    await page.route(`**/${pattern}*.json*`, route => unavailable
      ? route.fulfill({ status: 503, body: "unavailable" })
      : route.continue())
    await page.goto(path, { waitUntil: "domcontentloaded" })
    const section = page.locator(panel)
    await expect(section.locator(".inline-load-error")).toBeVisible()
    await expect(section.getByText(/暂无/)).toHaveCount(0)
    const url = page.url()
    unavailable = false
    await section.getByRole("button", { name: "重试", exact: true }).click()
    await expect(section.locator(".inline-load-error")).toHaveCount(0)
    await expect(section.locator(".comment-ranking-row").first()).toBeVisible()
    expect(page.url()).toBe(url)
    expect(errors).toEqual([])
  })
}
