import { expect, test } from "@playwright/test"
import { readFileSync } from "node:fs"
import { formatNumber } from "../../src/utils/format"

const scores = JSON.parse(readFileSync("public/dynamic-engagement.json", "utf8")).top_posts.score as Array<{
  id: number
  value: number
}>

test("supports composite engagement ranking with pagination and URL state", async ({ page }) => {
  await page.goto("/?tab=engagement")
  const controls = page.getByLabel("热门帖子排序指标")
  const posts = page.locator("#engagement-posts")
  const pagination = page.getByRole("navigation", { name: "热门帖子分页" })
  await expect(controls.locator(".active")).toHaveText("收藏")
  await expect(controls.getByRole("button")).toHaveText(["综合", "收藏", "感谢", "投票", "点击"])
  await pagination.getByRole("button", { name: "3", exact: true }).click()
  await controls.getByRole("button", { name: "综合", exact: true }).click()
  await expect(posts.locator(".ranking-pagination > span")).toHaveText("Top 200 · 第 1 / 20 页")
  await expect.poll(() => new URL(page.url()).searchParams.get("postSort")).toBe("score")
  await expect(posts.locator(".content-list-row").first()).toHaveAttribute("href", `https://www.v2ex.com/t/${scores[0].id}`)
  await expect(posts.locator(".content-list-value").first()).toHaveText(`${formatNumber(scores[0].value, 1)} 分`)
  await expect(posts.locator("header .score-formula")).toContainText("收藏 × 3 + 感谢 × 5")
  await pagination.getByRole("button", { name: "20", exact: true }).click()
  await page.reload()
  await expect(controls.locator(".active")).toHaveText("综合")
  await expect(posts.locator(".ranking-pagination > span")).toHaveText("Top 200 · 第 20 / 20 页")
  await expect(posts.locator(".content-list-row").first()).toHaveAttribute("href", `https://www.v2ex.com/t/${scores[190].id}`)
  await controls.getByRole("button", { name: "收藏", exact: true }).click()
  await expect(posts.locator(".ranking-pagination > span")).toHaveText("Top 200 · 第 1 / 20 页")
  await expect(posts.locator(".score-formula")).toHaveCount(0)
  await expect.poll(() => new URL(page.url()).searchParams.get("postSort")).toBeNull()
})

test("keeps the first, current and last page accessible on one row", async ({ page }) => {
  const nav = page.getByRole("navigation", { name: "热门评论分页" })
  const current = nav.locator('[aria-current="page"]')
  for (const width of [320, 390, 768]) {
    await page.setViewportSize({ width, height: 800 })
    await page.goto("/?tab=engagement&commentPage=25")
    for (const number of [25, 50, 1]) {
      if (number !== 25) {
        await nav.getByRole("button", { name: String(number), exact: true }).click()
      }
      await expect(current).toHaveText(String(number))
      await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
      await expect.poll(() => nav.evaluate(row => {
        const back = document.querySelector(".back-to-top-button")!.getBoundingClientRect()
        const buttons = [...row.querySelectorAll("button")].map(button => button.getBoundingClientRect())
        return row.scrollWidth <= row.clientWidth && buttons.every(rect =>
          rect.top === buttons[0].top && rect.width >= 28 && rect.right <= back.left)
      })).toBe(true)
    }
    await expect(nav.getByRole("button", { name: "上一页" })).toBeDisabled()
  }
})

test("keeps composite engagement controls readable on narrow screens", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 740 })
  await page.goto("/?tab=engagement&postSort=score&postPage=2")
  const controls = page.getByLabel("热门帖子排序指标")
  await expect(controls.locator(".active")).toHaveText("综合")
  await expect(page.locator("#engagement-posts .ranking-pagination > span")).toHaveText("Top 200 · 第 2 / 20 页")
  const positions = await controls.getByRole("button").evaluateAll(buttons => buttons.map(button => {
    const rect = button.getBoundingClientRect()
    return { left: rect.left, right: rect.right, top: rect.top, width: rect.width }
  }))
  expect(new Set(positions.map(item => Math.round(item.top))).size).toBe(1)
  expect(positions.every(item => item.width >= 40 && item.left >= 0 && item.right <= 320)).toBe(true)
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
})
