import { expect, test } from "@playwright/test"
import { readFileSync } from "node:fs"
import type { PresentationSlide } from "../../src/types/presentation"

const presentation = JSON.parse(readFileSync("public/dynamic-observations.json", "utf8")).presentation
const contentMetadata = JSON.parse(readFileSync("public/dynamic-content-hotspots-index.json", "utf8")).metadata
const slides: PresentationSlide[] = presentation.slides || []
const entry = "/?tab=observations&observation=presentation"

function chartCount(slide: PresentationSlide, expanded: boolean) {
  return (slide.chart ? 1 : 0) + (slide.panels?.length || 0) + (expanded ? (slide.takeaways || []).filter(item => item.chart).length : 0)
}

test("keeps every presentation page readable and all charts inside the page", async ({ page }) => {
  test.setTimeout(100_000)
  expect(slides).toHaveLength(slides.some(slide => slide.id === "ai-pairs") ? 22 : 21)
  const errors: string[] = []
  page.on("pageerror", error => errors.push(error.message))
  page.on("console", message => { if (message.type() === "error") errors.push(message.text()) })
  await page.goto(entry)
  const stage = page.locator(".deck-stage")
  for (const [index, slide] of slides.entries()) {
    await expect(stage).toHaveAttribute("data-slide", slide.id)
    await expect(page.locator(".deck-counter")).toHaveText(`${index + 1} / ${slides.length}`)
    await expect(page.locator(".deck-counter")).toHaveCount(1)
    const expanded = await page.locator(".deck-body").evaluate(element => element.clientHeight >= 650 && window.innerWidth >= 1100)
    const count = chartCount(slide, expanded)
    await expect(stage.locator("canvas")).toHaveCount(count)
    for (let chartIndex = 0; chartIndex < count; chartIndex += 1) {
      await expect.poll(async () => stage.locator("canvas").nth(chartIndex).evaluate((canvas: HTMLCanvasElement) => {
        const pixels = canvas.getContext("2d")!.getImageData(0, 0, canvas.width, canvas.height).data
        let colored = 0
        for (let offset = 0; offset < pixels.length; offset += 16) {
          if (pixels[offset + 3] > 40 && Math.max(pixels[offset], pixels[offset + 1], pixels[offset + 2]) - Math.min(pixels[offset], pixels[offset + 1], pixels[offset + 2]) > 35) colored += 1
        }
        return colored
      }), { message: `nonblank chart: ${slide.id}` }).toBeGreaterThan(50)
    }

    const layout = await stage.evaluate(element => {
      const box = element.getBoundingClientRect()
      const chart = element.querySelector<HTMLElement>("[data-deck-chart]")?.getBoundingClientRect()
      const note = element.querySelector<HTMLElement>(".deck-note")?.getBoundingClientRect()
      const body = element.querySelector<HTMLElement>(".deck-body")!
      const blocks = [...element.querySelectorAll<HTMLElement>("h2, h3, p, dt, dd, blockquote, .deck-timeline li, .deck-takeaways strong")]
      return {
        overflows: document.documentElement.scrollWidth > document.documentElement.clientWidth || element.scrollWidth > element.clientWidth + 1,
        clippedBlocks: blocks.filter(block => block.clientWidth && block.scrollWidth > block.clientWidth + 1).map(block => block.textContent),
        noteFits: !note || note.bottom <= box.bottom,
        chartFits: !chart || (chart.left >= box.left && chart.right <= box.right && (window.innerWidth <= 900 || chart.bottom <= (note?.top || box.bottom))),
        stageFits: box.height <= window.innerHeight,
        bodyFits: window.innerWidth <= 900 || body.scrollHeight <= body.clientHeight + 2,
        chartHeight: chart?.height,
        minFont: Math.min(...blocks.map(block => Number.parseFloat(getComputedStyle(block).fontSize))),
      }
    })
    expect(layout, slide.id).toMatchObject({ overflows: false, clippedBlocks: [], noteFits: true, chartFits: true, stageFits: true, bodyFits: true })
    expect(layout.minFont, slide.id).toBeGreaterThanOrEqual(12)
    if (slide.chart) expect(layout.chartHeight, slide.id).toBeGreaterThanOrEqual(240)
    if (index < slides.length - 1) await page.getByRole("button", { name: "下一页", exact: true }).click()
  }
  expect(errors).toEqual([])
})

test("separates annual chart headings from the preceding plot and the year axis", async ({ page }) => {
  await page.goto(`${entry}&slide=overview`)
  const chart = page.locator('[data-slide="overview"] .deck-chart-canvas')
  await expect(chart.locator("canvas")).toBeVisible()
  const layout = await chart.evaluate(async element => {
    const path = "/src/chartRuntime.ts"
    const instance = (await import(path)).chartFor(element)
    const { grid, yAxis } = instance.getOption()
    return {
      gaps: grid.slice(1).map((lane: { top: number }, i: number) =>
        lane.top - yAxis[i + 1].nameGap - yAxis[i + 1].nameTextStyle.fontSize - grid[i].top - grid[i].height),
      bottom: instance.getHeight() - grid.at(-1).top - grid.at(-1).height,
      overflow: element.closest(".deck-body")!.scrollHeight - element.closest(".deck-body")!.clientHeight,
    }
  })
  expect(layout.gaps).toHaveLength(2)
  expect(Math.min(...layout.gaps)).toBeGreaterThanOrEqual(18)
  expect(layout.bottom).toBeGreaterThanOrEqual(31)
  expect(layout.overflow).toBeLessThanOrEqual(1)
})

test("uses actual top-five records and keeps the counter at the bottom right", async ({ page }) => {
  const styles = []
  for (const id of ["favorites", "thanks", "comment-thanks"]) {
    await page.goto(`${entry}&slide=${id}`)
    const slide = slides.find(item => item.id === id)!
    const records = id === "comment-thanks" ? slide.comments! : slide.posts!
    expect(records).toHaveLength(5)
    const links = page.locator(".deck-ranking h3 a")
    await expect(links).toHaveCount(5)
    for (let index = 0; index < records.length; index++) await expect(links.nth(index)).toHaveAttribute("href", records[index].url)
    await expect(page.locator(".deck-ranking blockquote")).toHaveCount(id === "comment-thanks" ? 5 : 0)
    await expect(page.locator(".deck-position")).toHaveText(["01", "02", "03", "04", "05"])
    const values = records.map(record => id === "favorites" && "favorites" in record ? record.favorites! : record.thanks!)
    expect(values).toEqual([...values].sort((a, b) => b - a))
    await expect(page.locator(".deck-rank-value")).toHaveText(values.map(value =>
      value.toLocaleString("zh-CN") + (id === "favorites" ? "收藏" : "感谢")))
    styles.push(await page.locator(".deck-ranking-item").first().evaluate(element => {
      const style = getComputedStyle(element)
      const heading = getComputedStyle(element.querySelector(".deck-entry > :first-child")!)
      const note = getComputedStyle(element.querySelector(".deck-meta")!)
      const value = getComputedStyle(element.querySelector(".deck-rank-value")!)
      return {
        background: style.backgroundColor, padding: style.padding, columns: style.gridTemplateColumns,
        gap: style.gap, heading: heading.fontSize, note: note.fontSize, value: value.fontSize,
        valueColor: value.color,
      }
    }))
    const position = await page.locator(".deck-note").evaluate(element => {
      const box = element.getBoundingClientRect()
      const counter = element.querySelector(".deck-counter")!.getBoundingClientRect()
      return { right: Math.abs(counter.right - box.right), inside: counter.bottom <= box.bottom + 1 }
    })
    expect(position.right).toBeLessThan(2)
    expect(position.inside).toBe(true)
  }
  expect(styles[1]).toEqual(styles[0])
  expect(styles[2]).toEqual(styles[0])
  if (page.viewportSize()!.width > 900) {
    await page.setViewportSize({ width: 1024, height: 720 })
    await expect.poll(() => page.locator(".deck-stories").evaluate(el => el.scrollHeight - el.clientHeight)).toBeLessThanOrEqual(1)
  }
  if (page.viewportSize()!.width <= 900) {
    await page.locator(".deck-note-mobile summary").click()
    await expect(page.locator(".deck-note-mobile p")).toBeVisible()
    await expect(page.locator(".deck-note-mobile p")).toContainText("usdc")
  }
})

test("restores slide URLs, normalizes unknown pages, and navigates through the directory", async ({ page }) => {
  await page.goto(`${entry}&slide=career`)
  await expect(page.locator(".deck-stage")).toHaveAttribute("data-slide", "career")
  await page.reload()
  await expect(page.locator(".deck-stage")).toHaveAttribute("data-slide", "career")
  await page.getByRole("button", { name: "演示目录", exact: true }).click()
  const directory = page.getByRole("navigation", { name: "演示章节", exact: true })
  await expect(directory.getByRole("button")).toHaveCount(slides.length)
  await directory.getByRole("button").filter({ hasText: slides.find(slide => slide.id === "housing")!.title }).click()
  await expect(page.locator(".deck-stage")).toHaveAttribute("data-slide", "housing")
  await expect(page).toHaveURL(/slide=housing/)
  await expect(directory).toHaveCount(0)
  await expect(page.getByRole("button", { name: "演示目录", exact: true })).toBeFocused()
  await page.keyboard.press("ArrowRight")
  await expect(page.locator(".deck-stage")).toHaveAttribute("data-slide", "finance")
  await page.goto(`${entry}&slide=unknown-page`)
  await expect(page.locator(".deck-stage")).toHaveAttribute("data-slide", "cover")
  await expect(page).not.toHaveURL(/slide=/)
})

test("presents all four interaction distributions with readable independent plots", async ({ page }) => {
  await page.goto(`${entry}&slide=scope`)
  await expect(page.locator("#deck-title")).toHaveText("浏览、收藏与感谢的规模分布")
  const panels = page.locator(".deck-distributions section")
  await expect(panels.locator("h3")).toHaveText(["帖子浏览", "帖子收藏", "帖子感谢", "评论感谢"])
  await expect(panels.locator("canvas")).toHaveCount(4)
  const sizes = await panels.evaluateAll(elements => elements.map(element => {
    const header = element.querySelector("header")!.getBoundingClientRect()
    const chart = element.querySelector("[data-deck-chart]")!.getBoundingClientRect()
    return { top: header.top, left: header.left, height: chart.height, headerFits: header.bottom <= chart.top + 1 }
  }))
  expect(sizes.every(item => item.headerFits && item.height >= 140)).toBe(true)
  if (page.viewportSize()!.width > 900) {
    expect(sizes[0].top).toBe(sizes[1].top)
    expect(sizes[2].top).toBe(sizes[3].top)
    expect(sizes[0].left).toBe(sizes[2].left)
  } else expect(sizes.every((item, index) => !index || item.top > sizes[index - 1].top)).toBe(true)
})

test("explains city rankings and only shows recruitment context with matching coverage", async ({ page }) => {
  const checkRecruitmentContext = async (id: string, expected: string[]) => {
    if (slides.find(slide => slide.id === id)?.findings?.length) {
      for (const text of expected) await expect(page.locator(".deck-findings")).toContainText(text)
    } else {
      // All-period node counts cannot describe the deck's completed-month window.
      expect(contentMetadata.preview_end_period > contentMetadata.default_end_period).toBe(true)
      await expect(page.locator(".deck-findings")).toHaveCount(0)
    }
  }
  await page.goto(`${entry}&slide=cities`)
  await expect(page.locator(".deck-stage")).toHaveAttribute("data-slide", "cities")
  await expect(page.locator(".deck-distributions h3")).toHaveText(["累计提及", "年度频率"])
  await expect(page.locator(".deck-distributions canvas")).toHaveCount(2)
  await expect(page.locator(".deck-note")).toContainText("每万篇同期帖子")
  await checkRecruitmentContext("cities", ["来自招聘节点的比例"])
  expect(slides.some(slide => slide.id === "conclusion")).toBe(false)
  await page.goto(`${entry}&slide=keyword-timeline`)
  await expect(page.locator(".deck-stage")).toHaveAttribute("data-slide", "keyword-timeline")
  await checkRecruitmentContext("keyword-timeline", ["来自招聘节点", "%"])
  await page.goto(`${entry}&slide=creation`)
  await expect(page.locator(".deck-heading")).toContainText("同期对比")
  await expect(page.locator(".deck-heading")).toContainText("每万帖")
})

test("keeps population order and evidence alongside a readable chart", async ({ page }) => {
  expect(presentation.charts.overview.series.map((item: { name: string }) => item.name)).toEqual(["新增成员", "帖子", "评论"])
  await page.goto(`${entry}&slide=career`)
  const stage = page.locator(".deck-stage")
  await expect(stage.locator("canvas")).toBeVisible()
  const layout = await stage.evaluate(element => {
    const chart = element.querySelector("[data-deck-chart]")!.getBoundingClientRect()
    const cases = element.querySelector(".deck-chart-cases")!.getBoundingClientRect()
    const style = getComputedStyle(element)
    const usableWidth = element.clientWidth - Number.parseFloat(style.paddingLeft) - Number.parseFloat(style.paddingRight)
    return { ratio: chart.width / usableWidth, casesBelow: cases.top >= chart.bottom, casesBeside: cases.left > chart.right }
  })
  if (page.viewportSize()!.width > 900) {
    expect(layout.ratio).toBeGreaterThan(.60)
    expect(layout.casesBeside).toBe(true)
  } else expect(layout.casesBelow).toBe(true)
  await page.goto(`${entry}&slide=explore`)
  await expect(stage).toHaveAttribute("data-slide", "explore")
  await expect(stage.locator(".deck-takeaways li")).toHaveCount(3)
  await expect(stage.getByRole("button", { name: "打开全站搜索" })).toBeVisible()
})

for (const viewport of [{ width: 1366, height: 768 }, { width: 1920, height: 1080 }]) {
  test(`fits all slides without clipping at ${viewport.width}x${viewport.height}, including fullscreen`, async ({ page }, testInfo) => {
    test.skip(testInfo.project.name === "mobile", "Desktop screen-fit matrix")
    test.setTimeout(100_000)
    await page.setViewportSize(viewport)
    await page.goto(entry)
    for (const fullscreen of [false, true]) {
      if (fullscreen) {
        await page.getByRole("button", { name: "全屏演示", exact: true }).click()
        await expect.poll(() => page.evaluate(() => !!document.fullscreenElement)).toBe(true)
        await page.keyboard.press("Home")
      }
      for (const [index, slide] of slides.entries()) {
        const stage = page.locator(".deck-stage")
        await expect(stage).toHaveAttribute("data-slide", slide.id)
        const expanded = await page.locator(".deck-body").evaluate(element => element.clientHeight >= 650 && window.innerWidth >= 1100)
        await expect(stage.locator("canvas")).toHaveCount(chartCount(slide, expanded))
        await expect.poll(() => stage.evaluate(element => {
          const body = element.querySelector<HTMLElement>(".deck-body")!
          const note = element.querySelector<HTMLElement>(".deck-note")!
          const box = element.getBoundingClientRect()
          const blocks = [...body.querySelectorAll<HTMLElement>("h3, p, blockquote, dl, .deck-case footer, .deck-search")]
          return {
            screen: box.bottom <= window.innerHeight + 1,
            body: body.scrollHeight <= body.clientHeight + 2,
            text: blocks.every(block => block.getBoundingClientRect().bottom <= note.getBoundingClientRect().top + 1),
            width: document.documentElement.scrollWidth <= window.innerWidth,
          }
        }), { message: `${slide.id}, fullscreen=${fullscreen}` }).toEqual({ screen: true, body: true, text: true, width: true })
        if (index < slides.length - 1) await page.getByRole("button", { name: "下一页", exact: true }).click()
      }
    }
  })
}

test("keeps navigation and search usable in fullscreen", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === "mobile", "Mobile uses a scrolling page")
  await page.goto(`${entry}&slide=overview`)
  await expect(page.locator(".deck-stage canvas")).toBeVisible()
  await page.getByRole("button", { name: "全屏演示", exact: true }).click()
  await expect.poll(() => page.evaluate(() => document.fullscreenElement?.classList.contains("deck-view"))).toBe(true)
  await expect(page.getByRole("button", { name: "下一页", exact: true })).toBeInViewport()
  await page.getByRole("button", { name: "下一页", exact: true }).click()
  await expect(page.locator(".deck-stage")).toHaveAttribute("data-slide", "node-evolution")
  await page.keyboard.press("End")
  await expect(page.locator(".deck-stage")).toHaveAttribute("data-slide", "explore")
  await page.getByRole("button", { name: "打开全站搜索", exact: true }).click()
  await expect.poll(() => page.evaluate(() => document.fullscreenElement === null)).toBe(true)
  await expect(page.getByRole("dialog", { name: "搜索看板", exact: true })).toBeVisible()
  await page.getByRole("button", { name: "关闭全局搜索", exact: true }).click()
  await expect(page.getByRole("button", { name: "打开全站搜索", exact: true })).toBeFocused()
  await expect(page.locator(".deck-stage").getByRole("button")).toHaveCount(1)
})

test("keeps mobile navigation visible while reading and resets the next page", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "mobile", "Mobile inner scrolling")
  await page.goto(`${entry}&slide=career`)
  const body = page.locator(".deck-body")
  await expect(page.locator(".deck-chart-cases")).toHaveCount(1)
  await body.evaluate(element => { element.scrollTop = element.scrollHeight })
  await expect.poll(() => body.evaluate(element => element.scrollTop)).toBeGreaterThan(0)
  await expect(page.getByRole("button", { name: "下一页", exact: true })).toBeInViewport()
  await page.getByRole("button", { name: "下一页", exact: true }).click()
  await expect(page.locator(".deck-stage")).toHaveAttribute("data-slide", "cities")
  await expect.poll(() => body.evaluate(element => element.scrollTop)).toBe(0)
})

test("keeps the page frame inside a short landscape viewport", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name === "mobile", "Explicit landscape viewport")
  await page.setViewportSize({ width: 844, height: 390 })
  await page.goto(`${entry}&slide=career`)
  await expect(page.locator(".deck-stage canvas")).toBeVisible()
  await expect.poll(() => page.locator(".deck-view").evaluate(element => element.getBoundingClientRect().bottom)).toBeLessThanOrEqual(390)
  const stage = page.locator(".deck-stage")
  await stage.evaluate(element => { element.scrollTop = element.scrollHeight })
  await expect(stage.locator(".deck-note")).toBeInViewport()
  await expect(page.getByRole("button", { name: "下一页", exact: true })).toBeInViewport()
})


test("chapter links open the first slide in each section", async ({ page }) => {
  test.skip(page.viewportSize()!.width <= 1000, "Small screens use the directory")
  await page.goto(entry)
  const chapters = page.getByRole("navigation", { name: "章节跳转" }).getByRole("button")
  await expect(chapters).toHaveCount(6)
  for (const [index, id] of ["cover", "topic-structure", "career", "finance", "scope", "summary"].entries()) {
    await chapters.nth(index).click()
    await expect(chapters.nth(index)).toHaveAttribute("aria-current", "step")
    await expect(page.locator(".deck-stage")).toHaveAttribute("data-slide", id)
  }
  await page.getByRole("button", { name: "下一页", exact: true }).click()
  await expect(page.locator(".deck-routes a")).toHaveCount(9)
  await page.locator(".deck-routes").getByRole("link", { name: "分享创造" }).click()
  await expect(page).toHaveURL(/node=create/)
})

test("compares title keywords on a shared scale with two original posts", async ({ page }) => {
  test.skip(contentMetadata.preview_end_period !== contentMetadata.default_end_period && !slides.some(s => s.id === "ai-pairs"), "Partial keyword aggregate")
  await page.goto(`${entry}&slide=ai-pairs`)
  const stage = page.locator('.deck-stage[data-slide="ai-pairs"]')
  await expect(stage.locator(".deck-distributions canvas")).toHaveCount(2)
  const charts = [presentation.charts.reset_terms, presentation.charts.ban_terms]
  expect(charts[0].axis_max).toBe(charts[1].axis_max)
  for (const [i, [word, name, id]] of [["重置", "Codex", 1230673], ["封号", "Claude", 1256017]].entries()) {
    const panel = stage.locator(".deck-distributions section").nth(i)
    await expect(panel).toContainText(String(word))
    await expect(panel).toContainText(String(name))
    expect(charts[i].categories).toHaveLength(5)
    const post = stage.locator(".deck-examples a").nth(i)
    await expect(post).toHaveAttribute("href", `https://www.v2ex.com/t/${id}`)
    await expect(post).toContainText(String(word))
  }
})

test("links the AI and gold discussion peaks to the corresponding posts", async ({ page }) => {
  for (const [id, posts] of [
    ["ai-topics", [1228376, 1234521, 1256081]],
    ["gold", [1127383, 1127580, 1189172]],
  ] as const) {
    await page.goto(`${entry}&slide=${id}`)
    const stage = page.locator(".deck-stage")
    await expect(stage).toHaveAttribute("data-slide", id)
    if (id === "ai-topics") {
      const names = presentation.charts.ai_topics.series.map((item: { name: string }) => item.name)
      const table = stage.locator(".deck-model-table")
      await expect(table.locator("tbody th")).toHaveText(names)
      expect([...names].sort()).toEqual(["Claude", "DeepSeek", "GLM", "GPT", "Gemini", "Kimi", "Qwen"])
      await expect(table).toHaveAccessibleName("AI 系列名称同期标题提及量")
      const chart = await stage.locator("canvas").first().boundingBox()
      const ranking = await table.boundingBox()
      expect(chart && ranking && (chart.x + chart.width <= ranking.x + 1 || chart.y + chart.height <= ranking.y + 1)).toBeTruthy()
    }
    await expect(stage.locator(".deck-examples a")).toHaveCount(3)
    for (const [index, post] of posts.entries()) {
      await expect(stage.locator(".deck-examples a").nth(index)).toHaveAttribute("href", `https://www.v2ex.com/t/${post}`)
    }
    if (page.viewportSize()!.width < 600) {
      await expect(stage.locator(".deck-mobile-peaks span")).toHaveCount(2)
      await expect(stage.locator(".deck-mobile-peaks span").last()).toBeInViewport()
    }
  }
})

test("separates summary from exploration and uses hourly bars and full-width AI examples", async ({ page }) => {
  expect(presentation.charts.activity.kind).toBe("hourly_bars")
  expect(presentation.charts.activity.series).toHaveLength(2)
  await page.goto(`${entry}&slide=summary`)
  await expect(page.locator(".deck-takeaways li")).toHaveCount(3)
  await expect(page.locator(".deck-comparison meter")).toHaveCount(6)
  await expect(page.locator(".deck-search")).toHaveCount(0)
  await page.goto(`${entry}&slide=finance`)
  await expect(page.locator(".deck-distributions canvas")).toHaveCount(2)
  await expect(page.locator(".deck-stage")).not.toContainText("加密")
  await page.goto(`${entry}&slide=ai-tools`)
  await expect(page.locator(".deck-examples a")).toHaveCount(3)
  await expect(page.locator(".deck-body-aside")).toHaveCount(0)
  await expect(page.locator(".deck-stage canvas")).toHaveCount(1)
  if (page.viewportSize()!.width > 900) {
    const aligned = await page.locator(".deck-examples a").evaluateAll(items => items.map(item => item.getBoundingClientRect().top))
    expect(new Set(aligned).size).toBe(1)
  }
})
