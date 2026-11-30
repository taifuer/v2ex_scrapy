import scrapy
import scrapy.http.response.html
from scrapy.spidermiddlewares.httperror import HttpError

from v2ex_scrapy import v2ex_parser
from v2ex_scrapy.DB import DB
from v2ex_scrapy.browser_request import DEFAULT_HTML_HOST, html_base_url
from v2ex_scrapy.items import MemberItem
from v2ex_scrapy.utils import parse_int


class V2exTopicSpider(scrapy.Spider):
    name = "v2ex-member"

    def __init__(self, start_id=1, end_id=635000, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.db = DB()
        self.start_id = parse_int(start_id, 1)
        self.end_id = parse_int(end_id, 635000)
        self.logger.info(f"start from member id {self.start_id}, end at {self.end_id}")

    def start_requests(self):
        base_url = html_base_url(getattr(self, "settings", {}).get("V2EX_HOST", DEFAULT_HTML_HOST))
        for i in range(self.start_id, self.end_id + 1):
            if not self.db.exist(MemberItem, i):
                yield scrapy.Request(
                    url=f"{base_url}/uid/{i}",
                    callback=self.parse,
                    errback=self.member_err,
                    cb_kwargs={"uid": i},
                )
            else:
                self.logger.info(f"skip member id:{i}, because it exists")

    def parse(self, response: scrapy.http.response.html.HtmlResponse, uid: int):
        yield from v2ex_parser.parse_member(response, expected_uid=uid)

    def closed(self, reason):
        self.db.close()

    def member_err(self, failure):
        if failure.check(HttpError) and failure.value.response.status == 404:
            yield MemberItem(
                username="",
                avatar_url="",
                create_at=0,
                social_link=[],
                uid=failure.request.cb_kwargs["uid"],
            )
