import shutil
import tempfile
import unittest
from pathlib import Path

from analysis.content_hotspots import (
    TitleTokenizer,
    _confirmed_detail_terms,
    _content_group_config,
    _normalize_tags,
    _tag_config,
    content_family_config,
    content_group_matches,
    expand_content_families,
)
from scripts.evaluate_title_keywords import evaluate, load_gold


ROOT = Path(__file__).resolve().parent.parent


class TitleKeywordQualityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tokenizer = TitleTokenizer(ROOT / "analysis")

    def test_reviewed_regression_corpus(self):
        report = evaluate(
            load_gold(ROOT / "analysis" / "title_keyword_gold.jsonl"),
            self.tokenizer,
        )

        self.assertGreaterEqual(report["precision"], 0.97)
        self.assertGreaterEqual(report["recall"], 0.95)
        self.assertGreaterEqual(report["exact_rate"], 0.90)
        self.assertEqual(report["constraint_pass_rate"], 1.0)

    def test_observed_title_boundaries_and_aliases(self):
        cases = load_gold(ROOT / "tests" / "title_keyword_boundaries.jsonl")
        self.assertEqual(evaluate(cases, self.tokenizer)["differences"], [])

    def test_product_aliases_and_automation_context(self):
        for title, present, absent in [
            ("用 EVEngine+AI 写游戏", {"AI"}, {"EVEngine+AI"}),
            ("用 C++ 写程序", {"C++"}, {"AI"}),
            ("指纹浏览器-多 Agent 操控", {"Agent"}, set()),
            ("让 agent 自动化你的浏览器", {"Agent"}, set()),
            ("浏览器 User-Agent 请求头", set(), {"Agent"}),
            ("从 PDD、SDD 到多 Agent 并行开发", {"Agent"}, {"拼多多"}),
            ("在 PDD 下单手机", {"拼多多"}, set()),
            ("CC/Codex 如何提交 PR", {"Claude Code", "Codex"}, set()),
            ("网站遭到 CC 攻击，Claude 的建议", set(), {"Claude Code"}),
            ("Claude 与 example.cc", set(), {"Claude Code"}),
            ("Agy 额度重置", {"Antigravity"}, set()),
            ("Agy 这个缩写", set(), {"Antigravity"}),
            ("Neon 数据库体验", set(), {"Gemini"}),
            ("Gemini 4 Neon 使用体验", {"Gemini"}, {"Neon"}),
        ]:
            with self.subTest(title=title):
                tokens = self.tokenizer.tokenize(title)
                self.assertTrue(present <= tokens, tokens)
                self.assertFalse(absent & tokens, tokens)

    def test_unrelated_dictionary_additions_do_not_shift_chinese_segmentation(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory)
            for path in (ROOT / "analysis").glob("content_*"):
                if path.suffix in {".txt", ".json"}:
                    shutil.copyfile(path, config / path.name)
            with (config / "content_detail_terms.txt").open("a", encoding="utf-8") as terms:
                for i in range(150):
                    terms.write(f"\nExampleProduct{i}")
            changed = TitleTokenizer(config)
            for title in ["交流经验", "上个月工资", "电脑包", "工作室", "新婚礼物"]:
                with self.subTest(title=title):
                    self.assertEqual(changed.tokenize(title), self.tokenizer.tokenize(title))

    def test_unicode_normalization_and_reviewed_phrase_protection(self):
        tokens = self.tokenizer.tokenize(
            "ＧＰＴ－４、模型上下文协议与向量数据库、创业板与科创板"
        )
        self.assertTrue({"GPT-4", "模型上下文协议", "向量数据库", "创业板", "科创板"} <= tokens)

    def test_domain_and_calendar_boundaries_and_model_context(self):
        tokenize = self.tokenizer.tokenize
        self.assertNotIn(".NET", tokenize("VPS.net php.net 263.net Css9.Net"))
        self.assertIn(".NET", tokenize("使用 .NET 开发"))
        self.assertIn("ASP.NET", tokenize("ASP.NET Core 开发"))
        self.assertNotIn("双十一", tokenize("双十二优惠与双十节"))
        self.assertIn("双十二", tokenize("双十二优惠"))
        self.assertIn("双十一", tokenize("双11优惠"))
        self.assertIn("GPT-4o", tokenize("GPT-4o 和 MBR 分区问题"))
        self.assertNotIn("GPT", tokenize("GPT 和 MBR 分区"))

    def test_family_members_keep_individual_counts_without_double_counting(self):
        _, families = content_family_config(ROOT / "analysis")
        for title, expected in [
            ("MBP、RMBP、MacBookPro 和 MacBook Air", {"MacBook", "MacBook Pro", "MacBook Air"}),
            ("Win11 和 Windows 10", {"Windows", "Windows 10", "Windows 11"}),
            ("Claude Opus 与 Sonnet", {"Claude", "Opus", "Sonnet"}),
            ("Claude-Code", {"Claude Code"}),
            ("Claude Code 与 Claude、Opus、Sonnet、Mythos", {"Claude Code", "Claude", "Opus", "Sonnet", "Mythos"}),
            ("ChatGPT 和 Codex", {"ChatGPT", "Codex"}),
            ("ChatGPT、GPT、GPT-4o、GPT-5 和 GPT-5", {"ChatGPT", "GPT", "GPT-4o", "GPT-5"}),
            ("GPT-4o、GPT4o 和 GPT-4", {"GPT", "GPT-4o", "GPT-4"}),
            ("找工作", {"工作", "找工作"}),
            ("腾讯云服务器", {"腾讯云", "云服务器", "服务器"}),
            ("JS 脚本", {"JS", "JavaScript", "脚本"}),
        ]:
            with self.subTest(title=title):
                actual = expand_content_families(self.tokenizer.tokenize(title), families)
                self.assertEqual(actual, expected)

    def test_compounds_and_ambiguous_entities_in_context(self):
        for title, expected, forbidden in [
            ("微信小程序的登录流程", {"微信", "小程序"}, {"程序"}),
            ("小程序员在缩小程序窗口", {"程序员", "程序"}, {"小程序"}),
            ("小程序和桌面程序", {"小程序", "程序"}, {"程序员"}),
            ("今年双 11 活动，明年双12", {"双十一", "双十二"}, set()),
            ("双 110 的问题", set(), {"双十一"}),
            ("二手手机与高性能笔记本电脑", {"二手", "手机", "性能", "笔记本", "电脑"}, set()),
            ("搜索引擎的源代码用了什么编程语言", {"搜索", "代码", "编程"}, set()),
            ("地铁站玩游戏", {"地铁", "游戏"}, set()),
            ("银行卡绑定中国联通和中国电信", {"银行", "联通", "电信"}, set()),
            ("白银行情", {"白银"}, {"银行"}),
            ("招商银行的电子设备数据备份", {"银行", "设备", "备份"}, set()),
            ("完全免费的英语听力和中文翻译", {"免费", "英语", "中文"}, set()),
            ("英特尔与英伟达", {"Intel", "NVIDIA"}, set()),
            ("百度云盘和百度网盘", {"百度网盘"}, {"百度"}),
            ("AppleWatch 与 Air Pods", {"Apple Watch", "AirPods"}, set()),
            ("Aliyun、Youku、Zhihu、Weibo、Weixin 和 Alipay", {"阿里云", "优酷", "知乎", "微博", "微信", "支付宝"}, set()),
            ("SwiftUI APIs", {"SwiftUI", "API"}, {"Swift"}),
            ("弹性工作制和工作效率", {"工作"}, set()),
            ("https://example.org/python，微信登录困难", {"微信", "登录"}, {"Python"}),
            ("联系邮箱help@example.org邮件咨询", {"邮箱", "邮件"}, set()),
            ("win7 升级 win8.1", {"Windows"}, {"Windows 10"}),
            ("iPhoneXS 与 iPadPro、iPadOS、AirPodsPro", {"iPhone", "iPad", "iPadOS", "AirPods"}, set()),
            ("VueJS、ReactJS、NextJS", {"Vue", "React", "Next.js"}, {"JS"}),
            ("ChatGPT Go 和 OpenCode Go 套餐", {"ChatGPT", "OpenCode"}, {"Go"}),
            ("试用 Windows To Go，Surface Laptop Go2", {"Windows"}, {"Go"}),
            ("用 OpenCode Go 维护 Go 项目", {"OpenCode", "Go"}, set()),
            ("Wi-Fi 6 天线和 MU-MIMO", {"WiFi"}, {"Mimo"}),
            ("用小米 MiMo-V2 分析无线信道", {"Mimo"}, set()),
            ("Apple Watch Hermes 表带", {"Apple Watch"}, {"Hermes"}),
            ("Hermes Agent 分析爱马仕", {"Hermes", "Agent"}, set()),
        ]:
            with self.subTest(title=title):
                tokens = self.tokenizer.tokenize(title)
                self.assertTrue(expected <= tokens, tokens)
                self.assertFalse(forbidden & tokens, tokens)

    def test_context_limits_category_not_search(self):
        _, groups = _content_group_config(ROOT / "analysis")
        for term, group, positive, negative in [
            ("远程", "career-work", "支持远程办公", "家庭电脑的远程桌面"),
            ("清仓", "finance-assets", "股票清仓", "清仓出售域名"),
            ("量化", "finance-assets", "量化交易", "大模型量化"),
            ("风控", "finance-assets", "银行风控", "论坛登录风控"),
            ("钱包", "finance-assets", "硬件钱包", "真皮钱包"),
            ("黄金", "finance-assets", "黄金投资", "爱奇艺黄金会员"),
            ("Qwen", "ai-models", "千问模型", "千问奶茶免单"),
        ]:
            for title, enabled in ((positive, True), (negative, False)):
                with self.subTest(title=title):
                    tokens = self.tokenizer.tokenize(title)
                    self.assertIn(term, tokens)
                    matches = content_group_matches(tokens, groups, title=title)
                    self.assertEqual(group in matches, enabled)
        self.assertIn("finance-assets", content_group_matches({"清仓"}, groups, title="今天清仓", node="invest"))
        self.assertNotIn("career-work", content_group_matches({"生计"}, groups, title="迫于生计"))

    def test_confirmed_terms_reach_relevant_groups(self):
        _, groups = _content_group_config(ROOT / "analysis")
        for group, terms in {
            "career-work": ["离职", "就业", "辞职", "转行", "裸辞", "被裁", "辞退"],
            "finance-assets": ["投资", "理财", "存款", "比特币", "以太坊"],
            "network-services": ["IPv6", "WiFi", "SSH", "1Password"],
            "ai-models": ["Vibe Coding", "Skill", "Harness", "Claude"],
            "devices-hardware": ["CPU", "SSD", "三星"],
        }.items():
            for term in terms:
                with self.subTest(group=group, term=term):
                    self.assertIn(group, groups[term])

    def test_unrepresented_annotation_types_are_not_scored(self):
        base = {"title": "AI", "id": "fixture", "category": "test"}
        self.assertIsNone(evaluate([{**base, "expected": ["AI"]}], self.tokenizer)["constraint_pass_rate"])
        self.assertIsNone(evaluate([{**base, "required": ["AI"]}], self.tokenizer)["precision"])

    def test_dashboard_audit_counts_only_published_entities_and_includes_parents(self):
        sample = [{"id": "a", "category": "test", "title": "MBP 和 MacBook Pro / Python",
                   "expected": ["MacBook Pro", "MacBook"]}]
        _, families = content_family_config(ROOT / "analysis")
        report = evaluate(sample, self.tokenizer, terms={"MacBook", "MacBook Pro"}, member_families=families)
        self.assertEqual(report["true_positives"], 2)
        self.assertEqual(report["differences"], [])

    def test_index_only_terms_do_not_override_longer_compounds(self):
        terms = _confirmed_detail_terms(ROOT / "analysis")
        self.assertTrue({"购买", "出售", "家庭", "本地", "小程序", "iPadOS", "模式"} <= terms)
        self.assertFalse({"家庭", "本地"} & self.tokenizer.tokenize("家庭版的本地化"))

    def test_life_keywords_and_synonyms_are_recognized(self):
        cases = [
            ("相亲聊到彩礼、婚礼和婚姻", {"相亲", "彩礼", "婚礼", "婚姻"}),
            ("异地恋结婚后请月嫂，考虑学区房", {"异地恋", "结婚", "月嫂", "学区房"}),
            ("女朋友和女友、男朋友和男友都在谈恋爱", {"女友", "男友", "恋爱"}),
            ("公积金提前还贷还是提前还款", {"公积金", "提前还贷", "提前还款"}),
            ("焦虑、失眠和抑郁症的心理咨询", {"焦虑", "失眠", "抑郁症", "心理咨询"}),
        ]
        for title, required in cases:
            with self.subTest(title=title):
                self.assertTrue(required <= self.tokenizer.tokenize(title))

    def test_related_topics_use_selected_canonical_names_and_deduplicate(self):
        selected = {"Git", "offer", "女友"}
        synonyms, stopwords = _tag_config(ROOT / "analysis", selected)
        tags = _normalize_tags(
            '["git", "GIT", "Offer", "OFFER", "女朋友", "女友", "pro"]',
            synonyms,
            stopwords,
        )
        self.assertEqual(tags & selected, selected)
        self.assertEqual(len(tags), 3)

    def test_life_keywords_do_not_match_across_word_boundaries(self):
        cases = [
            ("新婚礼物怎么选？", {"婚礼"}),
            ("结婚礼金和新婚礼物", {"婚礼"}),
            ("部分手游登录失败", {"分手"}),
            ("区分手机和电脑的请求", {"分手"}),
            ("医保积分手册", {"分手"}),
            ("能不能利用 12306 给人代买车票来牟利", {"买车"}),
            ("光环新网机房租用一个机柜", {"房租"}),
            ("国际宠物业高峰论坛", {"物业"}),
        ]
        for title, forbidden in cases:
            with self.subTest(title=title):
                self.assertFalse(forbidden & self.tokenizer.tokenize(title))
        self.assertIn("分手", self.tokenizer.tokenize("分手了，部分手游也不想玩了"))

    def test_ambiguous_words_do_not_trigger_life_content_groups(self):
        _, term_groups = _content_group_config(ROOT / "analysis")
        for title in ["对象存储", "Mac 睡眠后无法唤醒", "旧显卡退休", "软件项目烂尾", "AI 伴侣"]:
            with self.subTest(title=title):
                groups = content_group_matches(self.tokenizer.tokenize(title), term_groups)
                self.assertNotIn("relationships-family", groups)
                self.assertNotIn("health-wellbeing", groups)

    def test_marriage_and_health_concepts_remain_distinct(self):
        self.assertEqual(
            self.tokenizer.tokenize("彩礼 婚礼 婚姻 结婚"),
            {"彩礼", "婚礼", "婚姻", "结婚"},
        )
        self.assertEqual(self.tokenizer.tokenize("抑郁 抑郁症"), {"抑郁", "抑郁症"})
        for compound, broader in [
            ("跑步机", "跑步"), ("焦虑症", "焦虑"),
            ("前女友", "女友"), ("前男友", "男友"),
            ("单身公寓", "单身"),
        ]:
            with self.subTest(compound=compound):
                tokens = self.tokenizer.tokenize(compound)
                self.assertIn(compound, tokens)
                self.assertNotIn(broader, tokens)


if __name__ == "__main__":
    unittest.main()
