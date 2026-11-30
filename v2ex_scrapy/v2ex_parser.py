import scrapy
import scrapy.http.response.html

import v2ex_scrapy.utils as utils
from v2ex_scrapy.items import (
    CommentItem,
    MemberItem,
    TopicItem,
    TopicSupplementItem,
)


def parse_display_int(value: str, default: int = 0) -> int:
    try:
        return int(value.replace(",", "").strip())
    except (AttributeError, ValueError):
        return default


def parse_member(response: scrapy.http.response.html.HtmlResponse, *, expected_uid: int | None = None, expected_name: str | None = None):
    """parse page like https://www.v2ex.com/member/oldshensheep"""

    username = response.xpath("//h1/text()").get("").strip()
    avatar_url = response.css(".avatar::attr(src)").get("-1")

    t = response.css(".cell td span.gray::text")
    no = int(t.re_first(r"第\s*(\d+)\s*号", "-1"))
    if (response.status != 200 or not username or no <= 0
            or (expected_uid is not None and no != expected_uid)
            or (expected_name is not None and username.casefold() != expected_name.casefold())):
        raise ValueError("Response is not the requested V2EX member profile")
    create_at = t.re_first(r"加入于 (.*)", "")

    social_list = []
    for i in response.xpath('//div[@class="widgets"]//a'):
        social_list.append({i.xpath(".//img/@alt").get(): i.xpath("./@href").get()})
    yield MemberItem(
        username=username,
        avatar_url=avatar_url,
        create_at=utils.time_to_timestamp(create_at),
        social_link=social_list,
        uid=no,
    )


def parse_comment(response: scrapy.http.response.html.HtmlResponse, topic_id):
    # Replies may be wrapped in #topic-replies rather than directly under #Main.
    reply_box = response.css('#Main .box > .cell[id^="r_"] > table')
    for reply_row in reply_box:
        comment_id = reply_row.xpath("..").css(".cell::attr(id)").re_first(r"\d+", "-1")
        # if not self.db.exist(CommentItem, comment_id):
        cbox = reply_row.css("tr")
        author_name = cbox.css(".dark::text").get("-1")
        reply_content = cbox.xpath('.//div[@class="reply_content"]').get("")
        reply_time = cbox.css(".ago::attr(title)").get("")
        thank_count = cbox.css(".fade::text").get("0")
        no = cbox.css(".no::text").get("-1")
        yield CommentItem(
            id_=int(comment_id),
            no=parse_display_int(no, -1),
            commenter=author_name,
            topic_id=topic_id,
            content=reply_content,
            create_at=utils.time_to_timestamp(reply_time),
            thank_count=parse_display_int(thank_count),
        )


def parse_topic(response: scrapy.http.response.html.HtmlResponse, topic_id):
    topic_title = response.xpath("string(//div[@class='header']/h1)").get("")
    topic_time = response.css(".header > small > span::attr(title)").get("0")
    topic_author = response.css(".header > small > a::text").get("")
    topic_node = response.css(".header a[href^='/go/']::attr(href)").re_first(
        r"/go/([^/?#]+)", ""
    )
    topic_click_count = response.css(".header > small::text").re_first(
        r"[\d,]+", "-1"
    )
    topic_tags = response.css(".tag::attr(href)").re(r"/tag/(.*)")
    topic_vote = response.xpath('(//a[@class="vote"])[1]/text()').re_first(
        r"[\d,]+", "0"
    )
    # need login, some topics may not have
    topic_favorite_count = -1
    topic_thank_count = -1
    if response.css(".topic_stats::text").get() is not None:
        topic_favorite_count = response.css(".topic_stats::text").re_first(
            r"([\d,]+) 人收藏", "0"
        )
        topic_thank_count = response.css(".topic_stats::text").re_first(
            r"([\d,]+) 人感谢", "0"
        )

    topic_content = response.css(".cell .topic_content").get("")
    topic_reply_count = response.css(".box > .cell > .gray::text").re_first(
        r"([\d,]+) 条回复", "0"
    )
    yield TopicItem(
        id_=topic_id,
        author=topic_author,
        title=topic_title,
        content=topic_content,
        create_at=utils.time_to_timestamp(topic_time),
        node=topic_node,
        tag=topic_tags,
        clicks=parse_display_int(topic_click_count, -1),
        votes=parse_display_int(topic_vote),
        thank_count=parse_display_int(topic_thank_count, -1),
        favorite_count=parse_display_int(topic_favorite_count, -1),
        reply_count=parse_display_int(topic_reply_count),
    )


def has_empty_reply_section(response, topic_id):
    """Recognize an authenticated, single-page reply section with no visible rows."""
    if response.status != 200 or not response.css(
        'a[href*="/signout"], a[onclick*="/signout"], '
        'button[onclick*="/signout"], form[action*="/signout"]'
    ):
        return False
    topic = next(parse_topic(response, topic_id))
    if (
        topic.clicks < 0 or topic.create_at <= 0 or not topic.author
        or not topic.node or not 0 < topic.reply_count <= 100
    ):
        return False
    boxes = response.css('#Main #topic-replies > .box')
    if len(boxes) != 1 or response.css('#Main [id^="r_"], #Main .reply_content'):
        return False
    # A header-only section is different from a changed/unrecognized reply row.
    children = boxes[0].xpath('./*')
    return (
        len(children) == 1
        and len(boxes[0].css('.cell')) == 1
        and bool(children[0].css('.cell > .gray'))
    )


def parse_topic_supplement(response: scrapy.http.response.html.HtmlResponse, topic_id):
    for i in response.css(".subtle"):
        subtle_content = i.xpath('string(div[@class="topic_content"])').get("")
        subtle_create_at = i.xpath(
            ".//span[@title and not(ancestor::*["
            "contains(concat(' ', normalize-space(@class), ' '), ' topic_content ')"
            "])]/@title"
        ).get("")
        yield TopicSupplementItem(
            topic_id=topic_id,
            content=subtle_content,
            create_at=utils.time_to_timestamp(subtle_create_at),
        )
