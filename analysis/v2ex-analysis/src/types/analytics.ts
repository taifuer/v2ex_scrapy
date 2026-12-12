export type TabId = "overview" | "content" | "community" | "engagement" | "observations" | "about"
export type ContentView = "topics" | "topic-detail" | "content-evolution" | "content-detail" | "nodes" | "node-detail" | "lifecycle"
export type OverviewView = "trend" | "distribution" | "month" | "year"
export type CommunityView = "trends" | "member-detail"
export type Grain = "month" | "year"
export type InteractionRanking = "score" | "favorite_count" | "thank_count" | "votes" | "clicks"
export type MemberEvolutionMetric = "topics" | "comments"
export type MemberConcentrationLimit = 10 | 50 | 100
export type MemberDirectionActivity = "topics" | "comments"
export type MemberDirectionDimension = "tags" | "content_terms" | "nodes"
export type PaginationItem = number | "gap-start" | "gap-end"

export type MemberConcentrationRow = [
  Grain,
  string,
  number,
  number,
  number,
  number,
  number,
  number,
  number,
  number,
]

export type PeriodMetric = {
  period: string
  topic_count: number
  comment_count: number
  member_count: number
  reply_count: number
  zero_reply_count: number
  click_sum: number
  favorite_sum: number
  thank_sum: number
}

export type RepresentativePost = {
  id: number
  period: string
  title: string
  node: string
  author?: string
  tags: string[]
  create_at: number
  clicks: number
  reply_count: number
  favorite_count: number
  thank_count: number
  votes?: number
  score: number
}

export type RepresentativeComment = {
  id: number
  topic_id: number
  commenter: string
  thank_count: number
  no: number
  topic_title: string
  content: string
  create_at: number
  topic_period: string
}

export type RepresentativeCommentSummary = {
  thanked_comments?: number
  comment_thanks?: number
}

export type SearchOption = {
  value: string
  label: string
  aliases?: string[]
  meta?: string
}

export type RankedItem = {
  key: string | number
  label: string
  value: string
  href?: string
  action?: string
  active?: boolean
  clickable?: boolean
}

export type RankedColumn = {
  key: string
  title: string
  subtitle?: string
  items: RankedItem[]
  groups?: Array<{
    key: string
    title: string
    items: RankedItem[]
  }>
}
