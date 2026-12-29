import hashlib
import heapq
import html
import json
import math
import re
import sqlite3
import unicodedata
import zlib
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jieba
from analysis.publication import connect_public_source
from analysis.builders.relations import RelationHistory
from v2ex_scrapy.analysis_policy import GROUP_EXCLUDED_NODES

try:
    from .builders.stage_hotspots import build_stage_hotspots
except ImportError:
    from builders.stage_hotspots import build_stage_hotspots


LOCAL_TIMEZONE = timezone(timedelta(hours=8))
RANKING_LIMIT = 30
PERIOD_POST_BUCKET_COUNT = 256
POSTS_PER_TERM_YEAR = 10
POSTS_PER_TERM_MONTH = 3
POSTS_PER_TERM_ACTIVE_MONTH = 5
ACTIVE_MONTH_MIN_TOPICS = 20
POSTS_PER_TERM_VERY_ACTIVE_MONTH = 10
VERY_ACTIVE_MONTH_MIN_TOPICS = 100
GLOBAL_CANDIDATE_LIMIT = 1500
PERIOD_CANDIDATE_LIMIT = 120
ANNUAL_CANDIDATE_LIMIT = 180
MIN_GLOBAL_COUNT = 20
MIN_MONTHLY_COUNT = 8
MIN_MONTHLY_AUTHORS = 5
MIN_ANNUAL_COUNT = 30
MIN_ANNUAL_AUTHORS = 15
DETAIL_ENTITY_GLOBAL_MIN_COUNT = 20
DETAIL_ENTITY_GLOBAL_MIN_AUTHORS = 15
DETAIL_ENTITY_GLOBAL_MIN_NODES = 3
DETAIL_ENTITY_LOW_VOLUME_MIN_COUNT = 10
DETAIL_ENTITY_LOW_VOLUME_MIN_AUTHORS = 8
DETAIL_ENTITY_LOW_VOLUME_MIN_NODES = 3
EXCLUDED_NODES = frozenset({"promotions"})
# Only these presentation pairs need monthly counts in addition to all-time rankings.
MONTHLY_RELATED_TERMS = {"重置": "Codex", "封号": "Claude", "DeepSeek": "Harness"}
TOKEN_CACHE_SCHEMA_VERSION = 7
# Keep the previous production model's approximate frequency scale. jieba adds
# each add_word frequency to its global denominator, even for duplicate words.
# Without a fixed scale a dictionary edit can change unrelated cached titles.
JIEBA_FREQUENCY_BASE = 165_000_000
TOKENIZER_CONTEXT_RULES = {
    "gpt": "disk-v2",
    ".net": "standalone-dot-v1",
    "体脂秤": "scale-v1",
    "agent": "browser-automation-v2",
    "pdd": "development-method-v1",
    "cc": "coding-tool-context-v1",
    "agy": "coding-tool-context-v1",
    "neon": "gemini-model-v1",
    "+ai": "plus-boundary-v1",
    "prompt": "shell-v1",
    "智能体": "scale-v1",
    "标普": "place-v1",
    "上证": "phrase-v1",
    "可灵": "flexible-v1",
    "套牢": "finance-v2",
    "移动": "carrier-v1",
    "平安": "brand-v1",
    "keep": "fitness-app-v1",
    "inbox": "google-product-v1",
    "分手": "partial-word-v1",
    "房租": "hosting-boundary-v1",
    "买车": "ticket-boundary-v1",
    "物业": "pet-industry-boundary-v1",
    "js": "programming-v2",
    "裁员": "arbitrator-v1",
    "go": "language-v2",
    "mimo": "wireless-v1",
    "hermes": "brand-v1",
    "小程序": "mini-app-v1",
    "双": "shopping-date-v1",
    "http": "url-delimiters-v1",
    "www.": "url-delimiters-v1",
    "@": "email-delimiters-v1",
    "opus": "model-v1",
    "量化": "lightweight-v1",
    "工作": "compound-v1",
    **{f"m{n}": "apple-chip-v2" for n in range(1, 6)},
    "agents": "ai-plural-v1",
}

TERM_BOUNDARIES = {
    "分手": re.compile(r"(?<![部区积评划])分手"),
    "房租": re.compile(r"(?<!机)房租(?!房)"),
    "买车": re.compile(r"买车(?![票位载])"),
    "物业": re.compile(r"(?<!宠)物业"),
    "量化": re.compile(r"(?<![轻数批质定向标])量化"),
    "工作": re.compile(r"工作(?!流|站|室|台|坊|区|簿|表|集|树|目录|空间)"),
    "找工作": re.compile(r"找工作(?!室|站|台|流)"),
    "被裁": re.compile(r"被裁(?!员|判|剪|切|掉.{0,3}(?:像素|尺寸))"),
    "裁员": re.compile(r"(?<!仲)裁员"),
}

# Match links before NFKC turns Chinese punctuation into valid URL characters.
URL_RE = re.compile(r"(?:https?://|www\.)[^\s，。；！？、：）】》」』<>]+", re.IGNORECASE)
EMAIL_RE = re.compile(r"[A-Za-z0-9_.+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
NUMERIC_RE = re.compile(r"[\d\W_]+", re.UNICODE)
AI_CONTEXT_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:AI|AIGC|LLM|ChatGPT|OpenAI|Claude|Gemini|DeepSeek|GPT[-\s]?[345](?:o|(?:\.\d+)+)?)"
    r"(?![A-Za-z0-9])|人工智能|大模型|模型|提示词|智能体",
    re.IGNORECASE,
)
GPT_DISK_CONTEXT_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:MBR|UEFI|GUID|fdisk|diskpart|clover|hackintosh)(?![A-Za-z0-9])|"
    r"磁盘|硬盘|分区|引导|启动盘|保护分区|U\s*盘|secrets\s+of\s+the\s+gpt",
    re.IGNORECASE,
)
USER_AGENT_CONTEXT_RE = re.compile(
    r"user[\s._-]*agent|用户代理|浏览器.{0,12}agent|agent.{0,12}浏览器|"
    r"twitter\s+agent|super\s+agent|free\s+agent|agent\s+desk|"
    r"puppet|zabbix|cloudstack|cloudera|javaagent|java[\s._-]+agent|"
    r"ssh[\s._-]+agent|forward[\s._-]+agent|agent[_-]nginx|"
    r"ocular\s+agent|cloudinsight\s+agent|gitlab.{0,20}agent|1password.{0,20}agent|"
    r"agents?\s+of\s+s\.?h\.?i\.?e\.?l\.?d|监控.{0,12}agent|agent.{0,12}监控",
    re.IGNORECASE,
)
BROWSER_AUTOMATION_RE = re.compile(
    r"多\s*agent|浏览器\s*agent|agent.{0,16}(?:操作|操控|控制|自动化|驱动).{0,10}(?:浏览器|chrome)|"
    r"浏览器.{0,12}agent.{0,12}(?:操控|操作|自动化)|agent\s*平台", re.I,
)
TOOL_ABBREVIATIONS = {"agy": "Antigravity", "cc": "Claude Code"}
TOOL_ABBREVIATION_RE = re.compile(r"(?<![a-z0-9_.@-])(agy|cc)(?![a-z0-9_])", re.I)
TOOL_CONTEXT_RE = re.compile(
    r"(?<![a-z0-9])(?:claude|anthropic|codex|cursor|gemini|opus|sonnet|antigravity|openai|"
    r"copilot|openclaw|gpt|mcp)(?![a-z0-9])|大模型|智能体|反重力|封号|额度|重置|限额", re.I,
)
PROMPT_NON_AI_CONTEXT_RE = re.compile(
    r"prompt[-_]?toolkit|oh[-\s]?my[-\s]?zsh|"
    r"(?:bash|zsh|shell|terminal|终端|命令行|ssh).{0,12}prompt|"
    r"prompt.{0,12}(?:bash|zsh|shell|terminal|终端|命令行|ssh)|"
    r"javascript|node\.?js|(?<![A-Za-z0-9])js(?![A-Za-z0-9])|"
    r"iterm|termius|panic|prompt\s*2|prompt2|prompt.{0,10}(?:降价|sale)|"
    r"prompt.{0,6}出\s*2|^\s*来分享一下你的\s+prompt\s*$|"
    r"(?:bash|zsh|powershell).{0,80}prompt|"
    r"(?:alert|confirm).{0,12}prompt|prompt.{0,12}(?:alert|confirm)",
    re.IGNORECASE,
)
SP500_FALSE_CONTEXT_RE = re.compile(r"坐标\s*普陀")
SSE_FALSE_CONTEXT_RE = re.compile(r"上证明")
KLING_EXPLICIT_CONTEXT_RE = re.compile(
    r"(?<![A-Za-z])kling(?:\s*ai)?(?![A-Za-z])|快手可灵", re.IGNORECASE
)
CHINA_MOBILE_CONTEXT_RE = re.compile(
    r"中国移动|移动(?:宽带|套餐|流量|话费|号码|手机卡|营业厅|客服|信号|口令|云盘|积分|权益)|"
    r"移动的(?:宽带|套餐|流量|话费|上传|下载|信号)",
    re.IGNORECASE,
)
PINGAN_BRAND_CONTEXT_RE = re.compile(
    r"中国平安|平安(?:保险|车险|人寿|银行|证券|集团|系|好车主|e生保|体检套餐)",
    re.IGNORECASE,
)
KEEP_APP_CONTEXT_RE = re.compile(
    r"(?<![A-Za-z])keep(?![A-Za-z]).{0,12}(?:运动|健身|会员|课程|app|应用|软件)|"
    r"(?:运动|健身|会员|课程|app|应用|软件).{0,12}(?<![A-Za-z])keep(?![A-Za-z])",
    re.IGNORECASE,
)
GOOGLE_INBOX_CONTEXT_RE = re.compile(
    r"google.{0,10}inbox|inbox.{0,16}(?:for\s+gmail|gmail|google|bundle|停服|关闭|替代)|"
    r"(?:android|网页版|手机版).{0,12}inbox|inbox.{0,12}(?:android|网页版|手机版)",
    re.IGNORECASE,
)
FINANCE_CONTEXT_RE = re.compile(
    r"股票|基金|金融|投资|仓位|满仓|A股|美股|港股|ETF|大盘|牛市|熊市|加仓|减仓|清仓|"
    r"抄底|回本|黄金|白银|债券|国债|期货|纳指|标普|上证|创业板|科创板|涨停|跌停|"
    r"比特币|加密货币|币价|BTC|Doge|FileCoin",
    re.IGNORECASE,
)
# These phrases have observed boundary errors inside longer Chinese runs.
# Isolate them before jieba so e.g. “更多重置” cannot be split at “多重”.
TITLE_PHRASE_RE = re.compile(
    r"大\s*A(?![A-Za-z0-9])(?:\s*股)?|(?<![a-z])A\s*股|"
    r"双\s*1[12](?![0-9])|(?<![缩减])小程序(?![员猿])|(?<=小)程序[员猿]|(?<=[缩减]小)程序|"
    r"重置|哔哩哔哩|拼多多|以太坊|百度云盘|工作流|找工作(?!室|站|台|流)|"
    r"黑色星期五|黑五|反重力|"
    r"通义千问|千问|裸辞|辞职|(?<!仲)裁员|被裁(?!员|判|剪|切)|辞退|二手车|比亚迪|考研",
    re.IGNORECASE,
)
APPLE_CHIP_SUFFIX_RE = re.compile(r"(?<![a-z0-9])(m[1-5])(?=(?:pro|max|ultra)(?![a-z]))", re.I)
CLOUD_SERVER_RE = re.compile(r"(阿里云|腾讯云)服务器|云服务器")
APPLE_CONTEXT_RE = re.compile(
    r"苹果|芯片|外接显示器|妙控|mac|apple|ipad|(?<![a-z])(?:r?mb[ap]|mini|air|studio)(?![a-z])|"
    r"m[1-5]\s*(?:pro|max|ultra)|m[1-5]\s*(?:和|与|还是|换|/|到|vs)\s*m[1-5]", re.I,
)
OTHER_CHIP_RE = re.compile(
    r"宝马|问界|佳能|华为|锤子|魅族|货币|社融|存款|相机|网关|rx100|canon|sony|eos|bmw|"
    r"镁光|英睿达|crucial|山灵|小牛|松拓|空气监测|斐讯|漫步者|x3[56]50|nanopi|bitlocker loader|"
    r"(?:core|surface|技术经理|小米笔记本|12\s*寸).{0,16}m[235](?![a-z0-9])|"
    r"m[24][\s-]*(?:移动硬盘|固态|硬盘|接口|插槽|盘|ssd|nvme)|(?:硬盘|固态|ssd|nvme)\s*m2", re.I,
)
JS_MERCHANT_RE = re.compile(
    r"奸商|二手|报价|[买卖]手机|手机\s*js|电脑城|华强北|水货|js.{0,5}(?:忽悠|骗|把戏|行情)|"
    r"(?:防御|识别|骗子|退款.{0,10})\s*js|(?:被|让)\s*js.{0,4}(?:坑|骗|忽悠)|深\s*js\s*票", re.I,
)
NON_LANGUAGE_GO_RE = re.compile(
    r"(?<![a-z])(?:cs[:\s-]*|(?:surface(?:\s+laptop)?|pok[eé]mon|let['’]?s|hbo|office|"
    r"windows\s+to|keys[\s-]+to|opencode|open\s+code|chatgpt)[\s-]+)go(?![a-z])|"
    r"(?<![a-z])go\s+(?:pro|go|home|plus)(?![a-z])", re.I,
)
WIRELESS_MIMO_RE = re.compile(
    r"wi[\s-]?fi|路由|天线|无线|频段|信道|网卡|基站|802\.11|mu[\s-]?mimo|"
    r"[1248]\s*[x*×]\s*[1248]", re.I,
)
NON_AI_HERMES_RE = re.compile(r"爱马仕|香水|乳液|apple\s*watch|react\s*native|JS\s*引擎", re.I)
NON_FINANCIAL_GOLD_RE = re.compile(
    r"黄金\s*(?:VIP|会员|年[卡费]|月卡|季卡|周卡|半年卡|眼|时代|时段|周|时间|比例|分割|搭档|档)|"
    r"脑黄金|爱奇艺|优酷|腾讯视频|芒果\s*TV", re.I,
)
# jieba may return a phrase as one long token or split it, depending on
# surrounding text. Only restore reviewed, unambiguous constituent mentions.
COMPOUND_MENTIONS = {
    "笔记本电脑": ("笔记本", "电脑"),
    "编程语言": ("编程",),
    "源代码": ("代码",),
    "搜索引擎": ("搜索",),
    "玩游戏": ("游戏",),
    "高性能": ("性能",),
    "二手手机": ("二手", "手机"),
    "地铁站": ("地铁",),
    "银行卡": ("银行",),
    "中国电信": ("电信",),
    "中国联通": ("联通",),
    "工作制": ("工作",),
    "工作量": ("工作",),
    "工作效率": ("工作",),
    "在工作中": ("工作",),
}
COMPOUND_RE = re.compile("|".join(map(re.escape, COMPOUND_MENTIONS)))
# Restore constituents only inside a segmented word. Searching the entire
# title for 银行 would also match “白银行情”.
COMPOUND_PARTS = ("银行", "技术", "英语", "中文", "免费", "设备", "备份")
NON_MODEL_OPUS_RE = re.compile(
    r"directory\s*opus|opus\s*(?:clip|magnum)|音频|音质|音乐|编解码|音轨|webm|aac|ogg|招待码", re.I,
)
AGENTS_RE = re.compile(r"(?<![a-z0-9])agents(?!\.md|[a-z0-9])", re.I)
REMOTE_JOB_RE = re.compile(
    r"远程(?:办公|上班|职位|岗位|求职|兼职|全职|团队|面试|入职|实习|招聘|工作)|"
    r"招[聘募人]|诚聘|求职|找工作|薪资|月薪|全职|兼职|内推|居家办公|远程.{0,12}\d+\s*k", re.I,
)
TRADING_RE = re.compile(
    r"股票|炒股|证券|A\s*股|港股|股市|美股|持仓|仓位|基金|期货|交易|策略回测|金融|投资|"
    r"理财|币圈|币价|比特币|以太坊|数字货币|BTC|ETF|牛市|熊市|大盘|大\s*A(?![a-z])", re.I,
)
MODEL_QUANTIZATION_RE = re.compile(r"模型|推理|显存|llm|gguf|int[48]|[248]bit|deepseek|qwen", re.I)
WALLET_RE = re.compile(
    r"支付|银行|微信|百度|数字|硬件|链上|私钥|助记词|冷钱包|热钱包|加密|以太|币|区块链|"
    r"apple\s*pay|web3|btc|eth|usdt|metamask", re.I,
)
FINANCIAL_RISK_RE = re.compile(r"银行|支付|信用卡|借[款贷]|贷[款记]|金融|汇款|转账|理财|交易|证券|基金|券商|paypal", re.I)
FINANCE_NODES = frozenset({"invest", "finance", "stocks", "bitcoin", "crypto"})
TITLE_TRANSLATION = str.maketrans(
    {
        "\u00a0": " ",
        "\u2007": " ",
        "\u202f": " ",
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
        "\u2212": "-",
    }
)


def tokenizer_runtime_rules() -> dict:
    return {
        "schema_version": TOKEN_CACHE_SCHEMA_VERSION,
        "engine": f"jieba:{getattr(jieba, '__version__', 'unknown')}:{JIEBA_FREQUENCY_BASE}",
        "normalization": "html-unescape+nfkc+dash+spaces-v2",
        "context_rules": {
            **TOKENIZER_CONTEXT_RULES,
            **{phrase: "/".join(terms) for phrase, terms in COMPOUND_MENTIONS.items()},
            **{term: "compound-part-v1" for term in COMPOUND_PARTS},
        },
    }


def normalize_title_text(value: str | None, *, strip_urls: bool = False) -> str:
    text = html.unescape(value or "")
    if strip_urls:
        text = URL_RE.sub(" ", text)
    normalized = unicodedata.normalize("NFKC", text)
    return normalized.translate(TITLE_TRANSLATION)


def _load_json(path: Path):
    with path.open(encoding="utf-8") as fp:
        return json.load(fp)


def content_family_config(analysis_dir: Path) -> tuple[dict[str, tuple[str, ...]], dict[str, str]]:
    families = {}
    member_families = {}
    for item in _load_json(analysis_dir / "content_families.json").get("families", []):
        term = str(item.get("term", "")).strip()
        members = tuple(dict.fromkeys(
            str(member).strip() for member in item.get("members", []) if str(member).strip()
        ))
        if not term or not members:
            raise ValueError("content families require a term and at least one member")
        if term in families or term in member_families or term in members:
            raise ValueError(f"duplicate or recursive content family term: {term}")
        families[term] = members
        for member in members:
            if member in families:
                raise ValueError(f"content family member is also a family term: {member}")
            previous = member_families.setdefault(member, term)
            if previous != term:
                raise ValueError(
                    f"content family member {member!r} belongs to both {previous!r} and {term!r}"
                )
    return families, member_families


def expand_content_families(tokens: set[str], member_families: dict[str, str]) -> set[str]:
    return tokens | {member_families[term] for term in tokens if term in member_families}


def _write_json(path: Path, payload):
    encoded = json.dumps(
        payload, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    if path.exists() and path.read_bytes() == encoded:
        return False
    temp_path = path.with_suffix(f"{path.suffix}.tmp")
    temp_path.write_bytes(encoded)
    temp_path.replace(path)
    return True


def _remove_stale_json(public_dir: Path, pattern: str, expected_names: set[str]):
    for path in public_dir.glob(pattern):
        if path.name not in expected_names:
            path.unlink()


def monthly_content_representative_limit(topic_count: int) -> int:
    if topic_count >= VERY_ACTIVE_MONTH_MIN_TOPICS:
        return POSTS_PER_TERM_VERY_ACTIVE_MONTH
    if topic_count >= ACTIVE_MONTH_MIN_TOPICS:
        return POSTS_PER_TERM_ACTIVE_MONTH
    return POSTS_PER_TERM_MONTH


def _load_word_set(path: Path) -> set[str]:
    with path.open(encoding="utf-8") as fp:
        return {
            line.strip().casefold()
            for line in fp
            if line.strip() and not line.lstrip().startswith("#")
        }


def _dictionary_terms(path: Path) -> list[str]:
    terms = []
    if not path.exists():
        return terms
    with path.open(encoding="utf-8") as fp:
        for raw_line in fp:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.rsplit(maxsplit=2)
            term = parts[0] if len(parts) >= 2 and parts[-2].isdigit() else line
            if term:
                terms.append(term)
    return terms


def _dictionary_entries(path: Path) -> dict[str, tuple[str, str]]:
    entries = {}
    with path.open(encoding="utf-8") as fp:
        for raw_line in fp:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.rsplit(maxsplit=2)
            if len(parts) >= 2 and parts[-2].isdigit():
                term = parts[0]
                settings = " ".join(parts[1:])
            else:
                term = line
                settings = ""
            if term:
                entries[term.casefold()] = (term, settings)
    return entries


def _configured_content_terms(analysis_dir: Path) -> set[str]:
    terms = set(_dictionary_terms(analysis_dir / "content_detail_terms.txt"))
    terms.update(_dictionary_terms(analysis_dir / "content_low_volume_terms.txt"))
    for group in _load_json(analysis_dir / "content_groups.json").get("groups", []):
        terms.update(str(term).strip() for term in group.get("terms", []) if str(term).strip())
    for family in _load_json(analysis_dir / "content_families.json").get("families", []):
        term = str(family.get("term", "")).strip()
        if term:
            terms.add(term)
        terms.update(
            str(member).strip()
            for member in family.get("members", [])
            if str(member).strip()
        )
    return terms


def _known_terms_pattern(terms: list[str]) -> str:
    # Factor common initials so a Chinese run need not try hundreds of ASCII
    # lookbehinds. Preserve longest-first ordering within each initial.
    groups = defaultdict(list)
    for term in terms:
        suffix = re.escape(term[1:])
        if term[-1].isascii() and term[-1].isdigit():
            suffix += r"(?![A-Za-z0-9])"
        elif term[-1].isascii() and term[-1].isalpha():
            suffix += r"(?![A-Za-z])"
        groups[term[0].lower()].append(suffix)
    ascii_terms, other_terms = [], []
    for first, suffixes in groups.items():
        target = ascii_terms if first.isascii() and first.isalnum() else other_terms
        target.append(re.escape(first) + "(?:" + "|".join(suffixes) + ")")
    if ascii_terms:
        other_terms.append(r"(?<![A-Za-z0-9])(?:" + "|".join(ascii_terms) + ")")
    return "|".join(other_terms)


class TitleTokenizer:
    def __init__(self, analysis_dir: Path):
        self.stopwords = _load_word_set(analysis_dir / "content_stopwords.txt")
        synonym_config = _load_json(analysis_dir / "content_synonyms.json")
        self.synonyms: dict[str, str] = {}
        for canonical, variants in synonym_config.items():
            self.synonyms[canonical.casefold()] = canonical
            for variant in variants:
                self.synonyms[str(variant).casefold()] = canonical

        dictionary_path = analysis_dir / "content_user_dict.txt"
        self.dictionary_entries = _dictionary_entries(dictionary_path)
        self.dictionary_terms = _dictionary_terms(dictionary_path)
        self.dictionary_canonical_terms = {
            term.casefold(): term for term in self.dictionary_terms
        }
        self.configured_canonical_terms = {
            term.casefold(): term
            for term in sorted(_configured_content_terms(analysis_dir), key=str.casefold)
        }
        self.canonical_terms = dict(self.dictionary_canonical_terms)
        for folded, term in self.configured_canonical_terms.items():
            self.canonical_terms.setdefault(folded, term)
        self.tokenizer = jieba.Tokenizer()
        with dictionary_path.open(encoding="utf-8") as dictionary:
            self.tokenizer.load_userdict(dictionary)
        for term in self.dictionary_terms:
            if " " not in term:
                self.tokenizer.add_word(term, freq=100000)
        self.protected_synonym_terms = {
            variant for variant in self.synonyms if " " not in variant
        }
        for variant in self.protected_synonym_terms:
            self.tokenizer.add_word(variant, freq=100000)

        self.supplemental_terms = set()
        for term in sorted(_configured_content_terms(analysis_dir), key=str.casefold):
            if (
                term.casefold() in self.dictionary_canonical_terms
                or term.casefold() in self.synonyms
            ):
                continue
            canonical = self.canonical(term)
            if self.should_drop(canonical):
                continue
            # A term that segments correctly in isolation may still split when
            # surrounded by other Chinese text. Protect every reviewed term.
            self.supplemental_terms.add(canonical)
            if " " not in canonical:
                self.tokenizer.add_word(canonical, freq=100000)

        self.tokenizer.total = JIEBA_FREQUENCY_BASE
        known = sorted(
            {
                term
                for term in [
                    *self.dictionary_terms,
                    *self.supplemental_terms,
                    *self.synonyms,
                ]
                if len(term) >= 2
            },
            key=len,
            reverse=True,
        )
        known_pattern = _known_terms_pattern(known)
        # Keep unknown Chinese and ASCII segments separate. Confirmed mixed-script
        # terms such as A股 still match the longer known-term alternatives first.
        generic_pattern = (
            r"[\u4e00-\u9fff]{2,}|\.[A-Za-z][A-Za-z0-9+#._-]*|"
            r"[A-Za-z][A-Za-z0-9+#]*(?:[._-][A-Za-z0-9+#]+)*"
        )
        self.segment_re = re.compile(
            f"{known_pattern}|{generic_pattern}" if known_pattern else generic_pattern,
            re.IGNORECASE,
        )

    def canonical(self, value: str) -> str:
        token = " ".join(normalize_title_text(value).strip().split())
        folded = token.casefold()
        if folded in self.synonyms:
            return self.synonyms[folded]
        if folded in self.canonical_terms:
            return self.canonical_terms[folded]
        if token.isascii():
            if token.isupper() or any(char.isdigit() for char in token):
                return token
            return token[:1].upper() + token[1:]
        return token

    def should_drop(self, token: str, check_stopwords: bool = True) -> bool:
        folded = token.casefold()
        if (
            not folded
            or (check_stopwords and folded in self.stopwords)
            or len(token) < 2
            or len(token) > 40
        ):
            return True
        if NUMERIC_RE.fullmatch(token):
            return True
        if not re.search(r"[A-Za-z\u4e00-\u9fff]", token):
            return True
        if re.fullmatch(r"[A-Za-z]{1}", token):
            return True
        if re.fullmatch(r"[\u4e00-\u9fff]{2}", token) and all(
            char in "这个那个什么怎么是否有点一下现在可以还是不是没有"
            for char in token
        ):
            return True
        return False

    def tokenize(self, title: str | None) -> set[str]:
        normalized = normalize_title_text(title, strip_urls=True)
        cleaned = " ".join(EMAIL_RE.sub(" ", URL_RE.sub(" ", normalized)).split())
        result = set()
        segmented = TITLE_PHRASE_RE.sub(r" \g<0> ", cleaned)
        if "云服务器" in cleaned:
            segmented = CLOUD_SERVER_RE.sub(r" \1 云服务器 ", segmented)
        segmented = APPLE_CHIP_SUFFIX_RE.sub(r"\1 ", segmented)
        segmented = re.sub(r"(?i)\bagents\.md\b", " ", segmented)
        segmented = re.sub(r"(?i)(?<=[a-z0-9])\+(?=ai(?![a-z0-9]))", " ", segmented)
        for match in self.segment_re.finditer(segmented):
            segment = match.group(0).strip()
            if not segment:
                continue
            known_segment = (
                segment.casefold() in self.synonyms
                or segment.casefold() in self.canonical_terms
            )
            if re.fullmatch(r"[\u4e00-\u9fff]{2,}", segment) and not known_segment:
                candidates = self.tokenizer.cut(segment, cut_all=False)
            else:
                candidates = (segment,)
            for candidate in candidates:
                token = self.canonical(candidate)
                if token.casefold() == ".net" and match.start() and re.match(
                    r"[A-Za-z0-9_.-]", segmented[match.start() - 1]
                ):
                    continue
                if not self.should_drop(token):
                    result.add(token)
                if len(candidate) > 2 and not known_segment and not candidate.isascii():
                    for part in COMPOUND_PARTS:
                        if part in candidate and not self.should_drop(part):
                            result.add(part)
        for match in COMPOUND_RE.finditer(cleaned):
            result.update(term for term in COMPOUND_MENTIONS[match[0]] if not self.should_drop(term))
        has_ai_context = bool(AI_CONTEXT_RE.search(cleaned))
        if "拼多多" in result and re.search(r"(?i)\b(?:sdd|tdd|bdd)\b|开发流程|驱动开发", cleaned):
            if not re.search(r"拼多多|拼夕夕|电商|购物|百亿补贴|下单", cleaned):
                result.discard("拼多多")
        if ("cc" in cleaned.lower() or "agy" in cleaned.lower()) and TOOL_CONTEXT_RE.search(cleaned):
            for match in TOOL_ABBREVIATION_RE.finditer(cleaned):
                if match[1].lower() == "cc" and re.search(r"攻击|抄送|DDoS|防御|Creative Commons", cleaned, re.I):
                    continue
                result.discard(self.canonical(match[1]))
                result.add(TOOL_ABBREVIATIONS[match[1].lower()])
        if "Neon" in result and re.search(r"Gemini\s*[\d.]*\s*Neon|Neon\s*模型", cleaned, re.I):
            if not re.search(r"数据库|postgres|serverless", cleaned, re.I):
                result.discard("Neon")
                result.add("Gemini")
        if "JS" in result and JS_MERCHANT_RE.search(cleaned) and not re.search(
            r"脚本|代码|前端|程序|网页|javascript", cleaned, re.I
        ):
            result.remove("JS")
        if "Go" in result and NON_LANGUAGE_GO_RE.search(cleaned):
            remaining = NON_LANGUAGE_GO_RE.sub(" ", cleaned)
            if not re.search(r"(?<![a-z])go(?:lang)?(?![a-z])", remaining, re.I):
                result.remove("Go")
        if "Mimo" in result and WIRELESS_MIMO_RE.search(cleaned) and not (
            has_ai_context or re.search(r"mimo[\s-]*v\d|推理|token", cleaned, re.I)
        ):
            result.remove("Mimo")
        if "Hermes" in result and NON_AI_HERMES_RE.search(cleaned) and not (
            has_ai_context or "Agent" in result
        ):
            result.remove("Hermes")
        if "Opus" in result and NON_MODEL_OPUS_RE.search(cleaned) and not re.search("claude", cleaned, re.I):
            result.remove("Opus")
        for chip in result & {"M1", "M2", "M3", "M4", "M5"}:
            if OTHER_CHIP_RE.search(cleaned) or (
                chip in {"M2", "M3", "M5"} and not APPLE_CONTEXT_RE.search(cleaned)
            ):
                result.remove(chip)
        if has_ai_context and "AI Agent" not in result and AGENTS_RE.search(cleaned):
            result.add("Agent")
        for term, pattern in TERM_BOUNDARIES.items():
            if term in result and not pattern.search(cleaned):
                result.remove(term)
        if "GPT" in result and GPT_DISK_CONTEXT_RE.search(cleaned) and not has_ai_context:
            result.remove("GPT")
        if "Agent" in result and USER_AGENT_CONTEXT_RE.search(cleaned) and not (
            has_ai_context or (BROWSER_AUTOMATION_RE.search(cleaned)
                               and not re.search(r"user[\s._-]*agent|用户代理|请求头|伪装|UA\b", cleaned, re.I))
        ):
            result.remove("Agent")
        if "Prompt" in result and PROMPT_NON_AI_CONTEXT_RE.search(cleaned) and not has_ai_context:
            result.remove("Prompt")
        if "智能体" in result and re.search(r"智能体(?:重|脂)", cleaned):
            result.remove("智能体")
        if "体脂秤" in cleaned:
            result.add("体脂秤")
            result.discard("脂秤")
        if "标普" in result and SP500_FALSE_CONTEXT_RE.search(cleaned):
            result.remove("标普")
        if "上证" in result and SSE_FALSE_CONTEXT_RE.search(cleaned):
            result.remove("上证")
        if (
            "可灵" in result
            and "可灵活" in cleaned
            and not KLING_EXPLICIT_CONTEXT_RE.search(cleaned)
        ):
            result.remove("可灵")
        if "套牢" in result and not FINANCE_CONTEXT_RE.search(cleaned):
            result.remove("套牢")
        if CHINA_MOBILE_CONTEXT_RE.search(cleaned):
            result.add("中国移动")
        if PINGAN_BRAND_CONTEXT_RE.search(cleaned):
            result.add("中国平安")
        if KEEP_APP_CONTEXT_RE.search(cleaned):
            result.add("Keep App")
        if GOOGLE_INBOX_CONTEXT_RE.search(cleaned):
            result.add("Google Inbox")
        return result

    def config_snapshot(self) -> dict:
        return {
            **tokenizer_runtime_rules(),
            "stopwords": sorted(self.stopwords),
            "synonyms": dict(sorted(self.synonyms.items())),
            "dictionary": {
                key: list(value) for key, value in sorted(self.dictionary_entries.items())
            },
            "configured_terms": dict(sorted(self.configured_canonical_terms.items())),
            "protected_synonym_terms": sorted(self.protected_synonym_terms),
            "supplemental_terms": sorted(self.supplemental_terms, key=str.casefold),
        }


def _month(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, LOCAL_TIMEZONE).strftime("%Y-%m")


def term_detail_bucket(term: str) -> str:
    return hashlib.sha256(term.encode("utf-8")).hexdigest()[:16]


def _hashed_bucket(value: str, bucket_count: int) -> str:
    digest = hashlib.sha1(value.encode("utf-8")).hexdigest()
    return format(int(digest[:8], 16) % bucket_count, "02x")


def _burst_score(
    count: int,
    total: int,
    baseline_count: int,
    baseline_total: int,
) -> float:
    if baseline_total <= 0:
        return 0.0
    current_rate = (count + 1.0) / (total + 500.0)
    baseline_rate = (baseline_count + 1.0) / (baseline_total + 500.0)
    return max(-6.0, min(6.0, math.log2(current_rate / baseline_rate)))


def _hot_score(count: int, authors: int, nodes: int, burst: float) -> float:
    author_ratio = min(1.0, authors / max(1, count))
    breadth = 0.82 + math.sqrt(author_ratio) * 0.18 + min(nodes, 12) * 0.012
    momentum = 1.0 + max(0.0, min(4.0, burst)) * 0.16
    return math.log1p(count) * breadth * momentum


def _rank_positions(counts: Counter) -> dict[str, int]:
    ranked = sorted(
        ((name, count) for name, count in counts.items() if count > 0),
        key=lambda item: (-item[1], item[0]),
    )
    return {name.casefold(): index for index, (name, _) in enumerate(ranked, 1)}


def _related_term_ranking(
    counts: Counter,
    allowed_terms: set[str],
    current_term: str,
    limit: int = 20,
) -> list[tuple[str, int]]:
    return sorted(
        (
            (term, count)
            for term, count in counts.items()
            if term in allowed_terms and term != current_term and count > 0
        ),
        key=lambda item: (-item[1], item[0].casefold(), item[0]),
    )[:limit]


def _engagement_score(row: sqlite3.Row) -> float:
    return (
        max(0, row["reply_count"])
        + max(0, row["favorite_count"]) * 3
        + max(0, row["thank_count"]) * 5
        + max(0, row["votes"]) * 2
        + math.log1p(max(0, row["clicks"]))
    )


def _load_representative_posts(
    source_db: Path,
    topic_ids: set[int],
    tag_synonyms: dict[str, str],
    tag_stopwords: set[str],
    selected_topics: set[str],
) -> dict[int, dict]:
    if not topic_ids:
        return {}
    source = connect_public_source(source_db)
    source.row_factory = sqlite3.Row
    source.execute("CREATE TEMP TABLE selected_topic_ids (id INTEGER PRIMARY KEY)")
    source.executemany(
        "INSERT INTO selected_topic_ids VALUES (?)",
        ((topic_id,) for topic_id in topic_ids),
    )
    posts = {}
    for row in source.execute(
        """
        SELECT topic.id, topic.author, topic.title, topic.node, topic.tag,
               topic.create_at, topic.clicks, topic.reply_count,
               topic.favorite_count, topic.thank_count, topic.votes
        FROM topic
        JOIN selected_topic_ids AS selected ON selected.id = topic.id
        ORDER BY topic.id
        """
    ):
        tags = _normalize_tags(row["tag"], tag_synonyms, tag_stopwords)
        posts[row["id"]] = {
            "id": row["id"],
            "title": row["title"],
            "node": row["node"] or "未分类",
            "tags": sorted(tags & selected_topics),
            "create_at": row["create_at"],
            "clicks": row["clicks"],
            "reply_count": row["reply_count"],
            "favorite_count": row["favorite_count"],
            "thank_count": row["thank_count"],
            "votes": row["votes"],
            "author": row["author"],
            "score": round(_engagement_score(row), 3),
        }
    source.close()
    return posts


def _push_top(heap: list, item: tuple, limit: int):
    if len(heap) < limit:
        heapq.heappush(heap, item)
    elif item > heap[0]:
        heapq.heapreplace(heap, item)


def _normalize_tags(raw: str | None, synonyms: dict[str, str], stopwords: set[str]) -> set[str]:
    try:
        values = json.loads(raw or "[]")
    except json.JSONDecodeError:
        values = []
    result = set()
    for value in values:
        tag = str(value).strip()
        canonical = synonyms.get(tag.casefold(), tag)
        if canonical and canonical.casefold() not in stopwords:
            result.add(canonical)
    return result


def _tag_config(
    analysis_dir: Path, selected_topics: set[str] | None = None
) -> tuple[dict[str, str], set[str]]:
    synonyms = {tag.casefold(): tag for tag in sorted(selected_topics or ())}
    for canonical, variants in _load_json(analysis_dir / "tag_synonyms.json").items():
        synonyms[canonical.casefold()] = canonical
        for variant in variants:
            synonyms[str(variant).casefold()] = canonical
    stopwords = {str(value).casefold() for value in _load_json(analysis_dir / "tag_stopwords.json")}
    return synonyms, stopwords


def _confirmed_detail_terms(analysis_dir: Path) -> set[str]:
    synonym_config = _load_json(analysis_dir / "content_synonyms.json")
    canonical_by_variant = {}
    for canonical, variants in synonym_config.items():
        canonical_by_variant[canonical.casefold()] = canonical
        for variant in variants:
            canonical_by_variant[str(variant).casefold()] = canonical
    terms = set(synonym_config)
    for term in _dictionary_terms(analysis_dir / "content_user_dict.txt"):
        terms.add(canonical_by_variant.get(term.casefold(), term))
    for term in _dictionary_terms(analysis_dir / "content_detail_terms.txt"):
        terms.add(canonical_by_variant.get(term.casefold(), term))
    for term in _dictionary_terms(analysis_dir / "content_index_only_terms.txt"):
        terms.add(canonical_by_variant.get(term.casefold(), term))
    for term in _dictionary_terms(analysis_dir / "content_low_volume_terms.txt"):
        terms.add(canonical_by_variant.get(term.casefold(), term))
    terms.update(
        canonical_by_variant.get(term.casefold(), term)
        for term in _configured_content_terms(analysis_dir)
    )
    stopwords = _load_word_set(analysis_dir / "content_stopwords.txt")
    return {term for term in terms if term.casefold() not in stopwords}


def _low_volume_detail_terms(analysis_dir: Path) -> set[str]:
    synonym_config = _load_json(analysis_dir / "content_synonyms.json")
    canonical_by_variant = {}
    for canonical, variants in synonym_config.items():
        canonical_by_variant[canonical.casefold()] = canonical
        for variant in variants:
            canonical_by_variant[str(variant).casefold()] = canonical
    stopwords = _load_word_set(analysis_dir / "content_stopwords.txt")
    return {
        canonical_by_variant.get(term.casefold(), term)
        for term in _dictionary_terms(analysis_dir / "content_low_volume_terms.txt")
        if term.casefold() not in stopwords
    }


def _content_group_config(analysis_dir: Path) -> tuple[list[dict], dict[str, set[str]]]:
    groups = _load_json(analysis_dir / "content_groups.json")["groups"]
    ids = set()
    term_groups: dict[str, set[str]] = defaultdict(set)
    for group in groups:
        group_id = str(group["id"])
        if group_id in ids:
            raise ValueError(f"duplicate content group id: {group_id}")
        ids.add(group_id)
        terms = []
        seen_terms = set()
        for raw_term in group.get("terms", []):
            term = str(raw_term).strip()
            if not term or term in seen_terms:
                continue
            seen_terms.add(term)
            terms.append(term)
            term_groups[term].add(group_id)
        group["terms"] = terms
    return groups, term_groups


def content_group_matches(
    tokens: set[str], term_groups: dict[str, set[str]], *, title: str = "", node: str = ""
) -> dict[str, set[str]]:
    matches: dict[str, set[str]] = defaultdict(set)
    for term in tokens:
        for group_id in term_groups.get(term, ()):
            # A literal match is still searchable even when it does not imply a category.
            if group_id == "career-work" and term == "远程":
                if node not in {"jobs", "cv", "remote"} and not REMOTE_JOB_RE.search(title):
                    continue
            if group_id == "finance-assets" and node not in FINANCE_NODES:
                if term == "黄金" and NON_FINANCIAL_GOLD_RE.search(title) and not TRADING_RE.search(title):
                    continue
                if term == "清仓" and not TRADING_RE.search(title):
                    continue
                if term == "量化" and not TRADING_RE.search(title) and (
                    node not in {"jobs", "cv"} or MODEL_QUANTIZATION_RE.search(title)
                ):
                    continue
                if term == "钱包" and not WALLET_RE.search(title):
                    continue
                if term == "风控" and not FINANCIAL_RISK_RE.search(title):
                    continue
            if group_id == "ai-models" and term == "Qwen" and "千问" in title:
                if re.search(r"免单|奶茶|红包|话费|优惠券|拉新", title) and not AI_CONTEXT_RE.search(title):
                    continue
            matches[group_id].add(term)
    return dict(matches)


def _qualifying_detail_terms(
    confirmed_terms: set[str],
    low_volume_terms: set[str],
    global_counts: Counter,
    term_author_sets: dict[str, set[int]],
    term_node_sets: dict[str, set[int]],
) -> set[str]:
    global_terms = {
        term
        for term in confirmed_terms
        if global_counts[term] >= DETAIL_ENTITY_GLOBAL_MIN_COUNT
        and len(term_author_sets.get(term, ())) >= DETAIL_ENTITY_GLOBAL_MIN_AUTHORS
        and len(term_node_sets.get(term, ())) >= DETAIL_ENTITY_GLOBAL_MIN_NODES
    }
    low_volume_global_terms = {
        term
        for term in low_volume_terms
        if global_counts[term] >= DETAIL_ENTITY_LOW_VOLUME_MIN_COUNT
        and len(term_author_sets.get(term, ())) >= DETAIL_ENTITY_LOW_VOLUME_MIN_AUTHORS
        and len(term_node_sets.get(term, ())) >= DETAIL_ENTITY_LOW_VOLUME_MIN_NODES
    }
    return global_terms | low_volume_global_terms


def _legacy_tokenizer_fingerprint(analysis_dir: Path) -> str:
    digest = hashlib.sha256(b"3")
    for name in ("content_stopwords.txt", "content_synonyms.json", "content_user_dict.txt"):
        digest.update(name.encode("ascii"))
        digest.update((analysis_dir / name).read_bytes())
    return digest.hexdigest()


def _tokenizer_fingerprint(snapshot: dict) -> str:
    encoded = json.dumps(
        snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _changed_tokenizer_terms(old: dict, new: dict) -> set[str] | None:
    if (
        old.get("schema_version") != new.get("schema_version")
        or old.get("engine") != new.get("engine")
        or old.get("normalization") != new.get("normalization")
    ):
        return None

    changed = set(old.get("stopwords", [])) ^ set(new.get("stopwords", []))
    changed.update(
        set(old.get("supplemental_terms", []))
        ^ set(new.get("supplemental_terms", []))
    )
    changed.update(
        set(old.get("protected_synonym_terms", []))
        ^ set(new.get("protected_synonym_terms", []))
    )
    for field in ("synonyms", "dictionary", "configured_terms", "context_rules"):
        old_values = old.get(field, {})
        new_values = new.get(field, {})
        for key in set(old_values) | set(new_values):
            old_value = old_values.get(key)
            new_value = new_values.get(key)
            if old_value == new_value:
                continue
            changed.add(key)
            for value in (old_value, new_value):
                if isinstance(value, str):
                    changed.add(value)
                elif isinstance(value, list) and value:
                    changed.add(str(value[0]))

    folded = {str(term).casefold() for term in changed if str(term).strip()}
    for synonyms in (old.get("synonyms", {}), new.get("synonyms", {})):
        for variant, canonical in synonyms.items():
            if variant.casefold() in folded or str(canonical).casefold() in folded:
                changed.update((variant, str(canonical)))
    return {str(term).strip() for term in changed if str(term).strip()}


def _legacy_config_snapshot(current: dict) -> dict:
    previous = json.loads(json.dumps(current))
    previous["protected_synonym_terms"] = []
    previous["supplemental_terms"] = []
    already_canonical = set(current.get("dictionary", {})) | set(
        current.get("synonyms", {})
    )
    previous["configured_terms"] = {
        key: display
        for key, display in current.get("configured_terms", {}).items()
        if key in already_canonical
        or not key.isascii()
        or display == key[:1].upper() + key[1:]
    }
    return previous


def _invalidate_matching_titles(
    cache: sqlite3.Connection,
    terms: set[str],
    min_valid_create_at: int,
) -> int:
    needles = sorted(
        {" ".join(normalize_title_text(term).casefold().split()) for term in terms if term.strip()},
        key=len, reverse=True,
    )
    if not needles:
        return 0
    pattern = re.compile("|".join(re.escape(term) for term in needles))
    rows = cache.execute(
        """
        SELECT topic.id, topic.title
        FROM source.topic AS topic
        JOIN title_tokens AS cached ON cached.topic_id = topic.id
        WHERE topic.clicks >= 0 AND topic.create_at >= ? AND topic.title != ''
        ORDER BY topic.id
        """,
        (min_valid_create_at,),
    )
    invalidated = 0
    batch = []
    for topic_id, title in rows:
        if not pattern.search(" ".join(normalize_title_text(title).casefold().split())):
            continue
        batch.append((topic_id,))
        if len(batch) >= 5000:
            cache.executemany("DELETE FROM title_tokens WHERE topic_id = ?", batch)
            invalidated += len(batch)
            batch.clear()
    if batch:
        cache.executemany("DELETE FROM title_tokens WHERE topic_id = ?", batch)
        invalidated += len(batch)
    return invalidated


def sync_title_token_cache(
    source_db: Path,
    analysis_dir: Path,
    min_valid_create_at: int,
    cache_db: Path | None = None,
) -> dict[str, int | str]:
    cache_path = cache_db or analysis_dir / "content_tokens.sqlite"
    cache = sqlite3.connect(cache_path, uri=True, timeout=120)
    cache.executescript(
        """
        CREATE TABLE IF NOT EXISTS metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS title_tokens (
            topic_id INTEGER PRIMARY KEY,
            title TEXT NOT NULL,
            tokens TEXT NOT NULL
        );
        """
    )
    cache.execute("ATTACH DATABASE ? AS source", (f"file:{source_db}?mode=ro",))
    tokenizer = TitleTokenizer(analysis_dir)
    config_snapshot = tokenizer.config_snapshot()
    fingerprint = _tokenizer_fingerprint(config_snapshot)
    cached_fingerprint = cache.execute(
        "SELECT value FROM metadata WHERE key = 'tokenizer_fingerprint'"
    ).fetchone()
    cached_config = cache.execute(
        "SELECT value FROM metadata WHERE key = 'tokenizer_config'"
    ).fetchone()
    invalidated = 0
    invalidation_mode = "none"
    if cached_fingerprint is None or cached_fingerprint[0] != fingerprint:
        previous_config = None
        if cached_config is not None:
            try:
                previous_config = json.loads(cached_config[0])
            except json.JSONDecodeError:
                previous_config = None
        elif (
            cached_fingerprint is not None
            and cached_fingerprint[0] == _legacy_tokenizer_fingerprint(analysis_dir)
        ):
            previous_config = _legacy_config_snapshot(config_snapshot)

        changed_terms = (
            _changed_tokenizer_terms(previous_config, config_snapshot)
            if previous_config is not None
            else None
        )
        if changed_terms is None:
            invalidated = cache.execute("SELECT COUNT(*) FROM title_tokens").fetchone()[0]
            cache.execute("DELETE FROM title_tokens")
            invalidation_mode = "full"
        elif changed_terms:
            invalidated = _invalidate_matching_titles(
                cache, changed_terms, min_valid_create_at
            )
            invalidation_mode = "targeted"
        else:
            invalidation_mode = "metadata"

    changed = cache.execute(
        """
        SELECT topic.id, topic.title
        FROM source.topic AS topic
        LEFT JOIN title_tokens AS cached ON cached.topic_id = topic.id
        WHERE topic.clicks >= 0 AND topic.create_at >= ? AND topic.title != ''
          AND (cached.topic_id IS NULL OR cached.title != topic.title)
        ORDER BY topic.id
        """,
        (min_valid_create_at,),
    )
    updated = 0
    batch = []
    for topic_id, title in changed:
        batch.append(
            (topic_id, title, json.dumps(sorted(tokenizer.tokenize(title)), ensure_ascii=False))
        )
        if len(batch) >= 5000:
            cache.executemany("INSERT OR REPLACE INTO title_tokens VALUES (?, ?, ?)", batch)
            updated += len(batch)
            batch.clear()
    if batch:
        cache.executemany("INSERT OR REPLACE INTO title_tokens VALUES (?, ?, ?)", batch)
        updated += len(batch)
    if cached_fingerprint is None or cached_fingerprint[0] != fingerprint or cached_config is None:
        cache.executemany("INSERT OR REPLACE INTO metadata VALUES (?, ?)", [
            ("tokenizer_fingerprint", fingerprint),
            ("tokenizer_config", json.dumps(config_snapshot, ensure_ascii=False,
                                            sort_keys=True, separators=(",", ":"))),
        ])
    cache.commit()
    total = cache.execute("SELECT COUNT(*) FROM title_tokens").fetchone()[0]
    cache.close()
    return {
        "updated": updated,
        "total": total,
        "invalidated": invalidated,
        "invalidation_mode": invalidation_mode,
    }


def attach_title_token_cache(source: sqlite3.Connection, analysis_dir: Path):
    cache_path = analysis_dir / "content_tokens.sqlite"
    source.execute("ATTACH DATABASE ? AS token_cache", (f"file:{cache_path}?mode=ro",))


def cached_title_tokens(row: sqlite3.Row) -> set[str]:
    return set(json.loads(row["cached_tokens"] or "[]"))


def _candidate_terms(
    period_counts: dict[str, Counter],
    period_totals: dict[str, int],
    global_counts: Counter,
    periods: list[str],
) -> set[str]:
    candidates = {
        term for term, count in global_counts.most_common(GLOBAL_CANDIDATE_LIMIT)
        if count >= MIN_GLOBAL_COUNT
    }
    rolling_counts = Counter()
    rolling_totals = 0
    history: deque[tuple[str, Counter]] = deque()
    annual_counts: dict[str, Counter] = defaultdict(Counter)
    for period in periods:
        counts = period_counts[period]
        candidates.update(
            term for term, count in counts.most_common(PERIOD_CANDIDATE_LIMIT)
            if count >= MIN_MONTHLY_COUNT
        )
        burst_ranked = []
        for term, count in counts.items():
            if count < MIN_MONTHLY_COUNT or global_counts[term] < MIN_GLOBAL_COUNT:
                continue
            burst = _burst_score(count, period_totals[period], rolling_counts[term], rolling_totals)
            burst_ranked.append((burst * math.log1p(count), term))
        candidates.update(term for _, term in sorted(burst_ranked, reverse=True)[:PERIOD_CANDIDATE_LIMIT])
        annual_counts[period[:4]].update(counts)
        rolling_counts.update(counts)
        rolling_totals += period_totals[period]
        history.append((period, counts))
        if len(history) > 12:
            old_period, old_counts = history.popleft()
            rolling_counts.subtract(old_counts)
            rolling_totals -= period_totals[old_period]
    for counts in annual_counts.values():
        candidates.update(
            term for term, count in counts.most_common(ANNUAL_CANDIDATE_LIMIT)
            if count >= MIN_ANNUAL_COUNT
        )
    return candidates


def build_content_hotspots(
    source_db: Path,
    public_dir: Path,
    analysis_dir: Path,
    min_valid_create_at: int,
    default_end_period: str,
    preview_end_period: str | None = None,
) -> dict:
    preview_end_period = preview_end_period or default_end_period
    cache_summary = sync_title_token_cache(
        source_db, analysis_dir, min_valid_create_at
    )
    period_counts: dict[str, Counter] = defaultdict(Counter)
    period_tag_counts: dict[str, Counter] = defaultdict(Counter)
    period_totals: Counter = Counter()
    global_counts: Counter = Counter()
    content_groups, term_groups = _content_group_config(analysis_dir)
    content_families, member_families = content_family_config(analysis_dir)
    family_members = set(member_families)
    family_peers = {}
    for family, members in content_families.items():
        peers = {family, *members}
        for term in peers:
            family_peers[term] = peers
    period_group_counts: dict[str, Counter] = defaultdict(Counter)
    period_group_term_counts: dict[str, dict[str, Counter]] = defaultdict(
        lambda: defaultdict(Counter)
    )
    selected_topics = {
        item["tag"]
        for item in _load_json(public_dir / "dynamic-topics.json").get("tags", [])
    }
    tag_synonyms, tag_stopwords = _tag_config(analysis_dir, selected_topics)

    source = connect_public_source(source_db)
    source.row_factory = sqlite3.Row
    attach_title_token_cache(source, analysis_dir)
    rows = source.execute(
        """
        SELECT topic.title, topic.node, topic.tag, topic.create_at,
               cached.tokens AS cached_tokens
        FROM topic
        JOIN token_cache.title_tokens AS cached ON cached.topic_id = topic.id
        WHERE topic.clicks >= 0 AND topic.create_at >= ? AND topic.title != ''
        ORDER BY topic.id
        """,
        (min_valid_create_at,),
    )
    for row in rows:
        period = _month(row["create_at"])
        if period > preview_end_period or (row["node"] or "").casefold() in EXCLUDED_NODES:
            continue
        period_totals[period] += 1
        tokens = expand_content_families(cached_title_tokens(row), member_families)
        period_counts[period].update(tokens)
        global_counts.update(tokens)
        if (row["node"] or "").casefold() not in GROUP_EXCLUDED_NODES:
            group_matches = content_group_matches(tokens, term_groups, title=row["title"], node=row["node"])
            period_group_counts[period].update(group_matches.keys())
            for group_id, matched_terms in group_matches.items():
                period_group_term_counts[period][group_id].update(matched_terms)
        period_tag_counts[period].update(
            tag.casefold() for tag in _normalize_tags(row["tag"], tag_synonyms, tag_stopwords)
        )

    periods = sorted(period_totals)
    candidates = _candidate_terms(period_counts, period_totals, global_counts, periods)
    confirmed_terms = _confirmed_detail_terms(analysis_dir)
    low_volume_terms = _low_volume_detail_terms(analysis_dir)
    candidates.update(confirmed_terms)
    author_sets: dict[tuple[str, str], set[int]] = defaultdict(set)
    node_sets: dict[tuple[str, str], set[int]] = defaultdict(set)
    node_counts: dict[str, Counter] = defaultdict(Counter)
    author_counts: dict[str, Counter] = defaultdict(Counter)
    term_author_sets: dict[str, set[int]] = defaultdict(set)
    term_node_sets: dict[str, set[int]] = defaultdict(set)
    topic_counts: dict[str, Counter] = defaultdict(Counter)
    post_heaps: dict[tuple[str, str], list] = defaultdict(list)
    candidate_related_counts: dict[str, Counter] = defaultdict(Counter)
    relation_history = RelationHistory("term")
    related_months = {term: Counter() for term in MONTHLY_RELATED_TERMS}
    monthly_post_heaps: dict[tuple[str, str], list] = defaultdict(list)
    rows = source.execute(
        """
        SELECT topic.id, topic.author, topic.title, topic.node, topic.tag,
               topic.create_at, topic.clicks, topic.reply_count,
               topic.favorite_count, topic.thank_count, topic.votes,
               cached.tokens AS cached_tokens
        FROM topic
        JOIN token_cache.title_tokens AS cached ON cached.topic_id = topic.id
        WHERE topic.clicks >= 0 AND topic.create_at >= ? AND topic.title != ''
        ORDER BY topic.id
        """,
        (min_valid_create_at,),
    )
    for row in rows:
        period = _month(row["create_at"])
        node = row["node"] or "未分类"
        if period > preview_end_period or node.casefold() in EXCLUDED_NODES:
            continue
        all_tokens = expand_content_families(cached_title_tokens(row), member_families)
        tokens = all_tokens & candidates
        if not tokens:
            continue
        author_hash = zlib.crc32((row["author"] or "").encode("utf-8"))
        node_hash = zlib.crc32(node.encode("utf-8"))
        tags = _normalize_tags(row["tag"], tag_synonyms, tag_stopwords)
        score = _engagement_score(row)
        for term in tokens:
            key = (period, term)
            if row["author"]:
                author_sets[key].add(author_hash)
                author_counts[term][row["author"]] += 1
                term_author_sets[term].add(author_hash)
            node_sets[key].add(node_hash)
            node_counts[term][node] += 1
            term_node_sets[term].add(node_hash)
            topic_counts[term].update(tags & selected_topics)
            _push_top(
                post_heaps[(term, period[:4])],
                (score, row["id"]),
                POSTS_PER_TERM_YEAR,
            )
            peers = tokens - family_peers.get(term, {term})
            candidate_related_counts[term].update(peers)
            relation_history.add(term, period, tags & selected_topics, peers, node, row["author"])
            if term in related_months and MONTHLY_RELATED_TERMS[term] in tokens:
                related_months[term][period] += 1
            _push_top(
                monthly_post_heaps[(term, period)],
                (score, row["id"]),
                monthly_content_representative_limit(period_counts[period][term]),
            )
    source.close()

    rolling_counts = Counter()
    rolling_totals = 0
    history: deque[tuple[str, Counter]] = deque()
    monthly_rankings: dict[str, list] = {}
    monthly_rows: dict[tuple[str, str], list] = {}
    monthly_tag_ranks: dict[str, dict[str, int]] = {}
    for period in periods:
        eligible = []
        period_rows = []
        tag_ranks = _rank_positions(period_tag_counts[period])
        monthly_tag_ranks[period] = tag_ranks
        for term, count in period_counts[period].items():
            if term not in candidates or count < MIN_MONTHLY_COUNT:
                continue
            authors = len(author_sets[(period, term)])
            nodes = len(node_sets[(period, term)])
            burst = _burst_score(count, period_totals[period], rolling_counts[term], rolling_totals)
            share = count / max(1, period_totals[period]) * 100
            score = _hot_score(count, authors, nodes, burst)
            tag_count = period_tag_counts[period][term.casefold()]
            item = [
                term, count, authors, nodes, round(share, 4), round(burst, 3), round(score, 4),
                tag_count, 0, tag_ranks.get(term.casefold(), 0), rolling_counts[term] == 0,
            ]
            period_rows.append(item)
            if term not in family_members and authors >= MIN_MONTHLY_AUTHORS and nodes >= 2:
                eligible.append(item)
        eligible.sort(key=lambda item: (-item[1], -item[6], item[0].casefold()))
        for rank, item in enumerate(eligible, 1):
            item[8] = rank
        for item in period_rows:
            monthly_rows[(period, item[0])] = item
        monthly_rankings[period] = eligible[:RANKING_LIMIT]
        rolling_counts.update(period_counts[period])
        rolling_totals += period_totals[period]
        history.append((period, period_counts[period]))
        if len(history) > 12:
            old_period, old_counts = history.popleft()
            rolling_counts.subtract(old_counts)
            rolling_totals -= period_totals[old_period]

    months_by_year: dict[str, list[str]] = defaultdict(list)
    for period in periods:
        months_by_year[period[:4]].append(period)
    annual_rankings: dict[str, list] = {}
    annual_rows: dict[str, dict[str, list]] = {}
    for year, year_periods in sorted(months_by_year.items()):
        counts = Counter()
        tag_counts_for_year = Counter()
        for period in year_periods:
            counts.update(period_counts[period])
            tag_counts_for_year.update(period_tag_counts[period])
        previous_periods = [f"{int(year) - 1}-{period[5:]}" for period in year_periods]
        previous_total = sum(period_totals.get(period, 0) for period in previous_periods)
        previous_counts = Counter()
        for period in previous_periods:
            previous_counts.update(period_counts.get(period, {}))
        total = sum(period_totals[period] for period in year_periods)
        tag_ranks = _rank_positions(tag_counts_for_year)
        eligible = []
        year_rows = {}
        for term, count in counts.items():
            if term not in candidates or count < MIN_ANNUAL_COUNT:
                continue
            authors = set().union(*(author_sets[(period, term)] for period in year_periods))
            nodes = set().union(*(node_sets[(period, term)] for period in year_periods))
            if len(authors) < MIN_ANNUAL_AUTHORS or len(nodes) < 2:
                continue
            burst = _burst_score(count, total, previous_counts[term], previous_total)
            share = count / max(1, total) * 100
            score = _hot_score(count, len(authors), len(nodes), burst)
            item = [
                term, count, len(authors), len(nodes), round(share, 4), round(burst, 3), round(score, 4),
                tag_counts_for_year[term.casefold()], 0, tag_ranks.get(term.casefold(), 0), previous_counts[term] == 0,
            ]
            year_rows[term] = item
            if term not in family_members:
                eligible.append(item)
        eligible.sort(key=lambda item: (-item[1], -item[6], item[0].casefold()))
        for rank, item in enumerate(eligible, 1):
            item[8] = rank
        annual_rows[year] = year_rows
        annual_rankings[year] = eligible[:RANKING_LIMIT]

    ranking_terms = {
        item[0]
        for ranking in [*monthly_rankings.values(), *annual_rankings.values()]
        for item in ranking
    }
    stage_hotspots = build_stage_hotspots(
        (
            (period, term, count)
            for period in periods
            for term, count in period_counts[period].items()
            if term in ranking_terms
        ),
        period_totals,
    )
    detail_entity_terms = _qualifying_detail_terms(
        confirmed_terms,
        low_volume_terms,
        global_counts,
        term_author_sets,
        term_node_sets,
    )
    final_terms = ranking_terms | detail_entity_terms
    selected_post_ids = {
        item[1]
        for heaps in (post_heaps, monthly_post_heaps)
        for key, heap in heaps.items()
        if key[0] in final_terms
        for item in heap
    }
    representative_posts = _load_representative_posts(
        source_db,
        selected_post_ids,
        tag_synonyms,
        tag_stopwords,
        selected_topics,
    )

    rows_by_year: dict[str, list] = defaultdict(list)
    for period in periods:
        for term in final_terms:
            count = period_counts[period][term]
            if not count:
                continue
            item = monthly_rows.get((period, term))
            if item is None:
                authors = len(author_sets[(period, term)])
                nodes = len(node_sets[(period, term)])
                share = count / max(1, period_totals[period]) * 100
                item = [
                    term, count, authors, nodes, round(share, 4), 0.0,
                    round(_hot_score(count, authors, nodes, 0.0), 4),
                    period_tag_counts[period][term.casefold()], 0,
                    monthly_tag_ranks[period].get(term.casefold(), 0), False,
                ]
            rows_by_year[period[:4]].append([period, *item])

    group_rows_by_year: dict[str, list] = defaultdict(list)
    group_term_rows_by_year: dict[str, list] = defaultdict(list)
    for period in periods:
        year = period[:4]
        for group_id, count in period_group_counts[period].items():
            group_rows_by_year[year].append([period, group_id, count])
        for group_id, counts in period_group_term_counts[period].items():
            for term, count in counts.items():
                group_term_rows_by_year[year].append([period, group_id, term, count])

    public_dir.mkdir(parents=True, exist_ok=True)
    year_shards = {}
    for year, rows in sorted(rows_by_year.items()):
        name = f"dynamic-content-hotspots-{year}.json"
        annual = [
            [year, *item] for term, item in annual_rows.get(year, {}).items()
            if term in final_terms
        ]
        _write_json(
            public_dir / name,
            {
                "year": year,
                "rows": sorted(rows),
                "annual_rows": sorted(annual),
                "group_rows": sorted(group_rows_by_year.get(year, [])),
                "group_term_rows": sorted(group_term_rows_by_year.get(year, [])),
                "stage_hotspots": {
                    "month": [
                        row for row in stage_hotspots["month"]
                        if row[2].startswith(year)
                    ],
                    "year": [
                        row for row in stage_hotspots["year"]
                        if row[2] == year
                    ],
                },
            },
        )
        year_shards[year] = name
    _remove_stale_json(
        public_dir,
        "dynamic-content-hotspots-*.json",
        {*year_shards.values(), "dynamic-content-hotspots-index.json"},
    )

    buckets = defaultdict(lambda: {"details": {}})
    term_index = {}
    rows_by_term: dict[str, list] = defaultdict(list)
    for rows in rows_by_year.values():
        for row in rows:
            rows_by_term[row[1]].append(row)
    posts_by_term: dict[str, list] = defaultdict(list)
    for (term, _), heap in post_heaps.items():
        if term in final_terms:
            posts_by_term[term].extend(
                representative_posts[item[1]] for item in sorted(heap, reverse=True)
            )
    monthly_posts_by_term: dict[str, dict[str, list]] = defaultdict(dict)
    for (term, period), heap in monthly_post_heaps.items():
        if term not in final_terms:
            continue
        posts = [
            {**representative_posts[item[1]], "period": period}
            for item in heap
        ]
        posts.sort(key=lambda post: (post["score"], post["id"]), reverse=True)
        monthly_posts_by_term[term][period] = posts
    period_post_buckets = {
        format(index, "02x"): {"posts": {}}
        for index in range(PERIOD_POST_BUCKET_COUNT)
    }
    synonyms = _load_json(analysis_dir / "content_synonyms.json")
    for term in sorted(final_terms, key=str.casefold):
        term_rows = rows_by_term[term]
        term_rows.sort(key=lambda row: row[0])
        bucket = term_detail_bucket(term)
        period_post_bucket = _hashed_bucket(term, PERIOD_POST_BUCKET_COUNT)
        posts = posts_by_term[term]
        posts.sort(key=lambda post: (post["create_at"], post["score"]), reverse=True)
        details = {
            "term": term,
            "total": global_counts[term],
            "author_total": len(term_author_sets[term]),
            "node_total": len(term_node_sets[term]),
            "rows": term_rows,
            "relations": relation_history.export(term, final_terms, author_counts[term], public_dir, _write_json),
            "annual_rows": [
                [year, *annual_rows[year][term]]
                for year in sorted(annual_rows)
                if term in annual_rows[year]
            ],
            "related_terms": _related_term_ranking(
                candidate_related_counts[term], final_terms, term
            ),
            "topics": sorted(
                topic_counts[term].items(),
                key=lambda item: (-item[1], item[0].casefold(), item[0]),
            )[:20],
            "nodes": node_counts[term].most_common(20),
            "authors": author_counts[term].most_common(20),
            "posts": posts,
        }
        if term in related_months and MONTHLY_RELATED_TERMS[term] in final_terms:
            details["related_months"] = {
                MONTHLY_RELATED_TERMS[term]: dict(sorted(related_months[term].items()))
            }
        if term in content_families:
            details["family_members"] = list(content_families[term])
        elif term in member_families:
            details["family"] = member_families[term]
        buckets[bucket]["details"][term] = details
        period_post_buckets[period_post_bucket]["posts"][term] = dict(
            sorted(monthly_posts_by_term.get(term, {}).items())
        )
        term_index[term] = {
            "bucket": bucket,
            "period_post_bucket": period_post_bucket,
            "total": global_counts[term],
            "first_period": term_rows[0][0],
            "last_period": term_rows[-1][0],
            "ranked": term in ranking_terms,
            "confirmed": term in confirmed_terms,
        }
        # Search accepts the abbreviation on its own; counting it still requires tool context.
        aliases = sorted({variant.casefold() for variant in synonyms.get(term, [])
                          if variant.casefold() != term.casefold()}
                         | {key for key, target in TOOL_ABBREVIATIONS.items() if target == term})
        if aliases:
            term_index[term]["aliases"] = aliases
        if term in content_families:
            term_index[term]["family_members"] = list(content_families[term])
        elif term in member_families:
            term_index[term]["family"] = member_families[term]
    for bucket, payload in buckets.items():
        _write_json(public_dir / f"dynamic-content-term-details-{bucket}.json", payload)
    for bucket, payload in period_post_buckets.items():
        _write_json(public_dir / f"dynamic-content-period-posts-{bucket}.json", payload)
    _remove_stale_json(
        public_dir,
        "dynamic-content-term-details-*.json",
        {f"dynamic-content-term-details-{bucket}.json" for bucket in buckets},
    )
    _remove_stale_json(
        public_dir,
        "dynamic-content-period-posts-*.json",
        {f"dynamic-content-period-posts-{bucket}.json" for bucket in period_post_buckets},
    )

    index = {
        "metadata": {
            "default_end_period": default_end_period,
            "preview_end_period": preview_end_period,
            "eligible_topics": sum(period_totals.values()),
            "candidate_terms": len(candidates),
            "selected_terms": len(final_terms),
            "ranking_terms": len(ranking_terms),
            "detail_entity_terms": len(detail_entity_terms),
            "confirmed_terms": len(confirmed_terms),
            "detail_entity_criteria": {
                "global": {
                    "titles": DETAIL_ENTITY_GLOBAL_MIN_COUNT,
                    "authors": DETAIL_ENTITY_GLOBAL_MIN_AUTHORS,
                    "nodes": DETAIL_ENTITY_GLOBAL_MIN_NODES,
                },
                "low_volume_global": {
                    "titles": DETAIL_ENTITY_LOW_VOLUME_MIN_COUNT,
                    "authors": DETAIL_ENTITY_LOW_VOLUME_MIN_AUTHORS,
                    "nodes": DETAIL_ENTITY_LOW_VOLUME_MIN_NODES,
                },
            },
            "low_volume_terms": len(low_volume_terms),
            "ranking_limit": RANKING_LIMIT,
            "baseline_months": 12,
            "representative_posts_per_year": POSTS_PER_TERM_YEAR,
            "representative_posts_per_month": POSTS_PER_TERM_MONTH,
            "representative_posts_per_active_month": POSTS_PER_TERM_ACTIVE_MONTH,
            "active_month_minimum_topics": ACTIVE_MONTH_MIN_TOPICS,
            "representative_posts_per_very_active_month": POSTS_PER_TERM_VERY_ACTIVE_MONTH,
            "very_active_month_minimum_topics": VERY_ACTIVE_MONTH_MIN_TOPICS,
            "excluded_nodes": sorted(EXCLUDED_NODES),
            "ranking_excluded_terms": sorted(family_members, key=str.casefold),
            "method": "每期 Top 30 排名与达到标题数、作者数和节点数门槛的人工确认词共同组成详情索引；普通词至少出现 20 次，人工复核的 AI 与理财实体可放宽到 10 次，不设固定收录总数；统计包含热词的主题标题数、标题热词共现、关联话题、作者与节点覆盖、过去 12 个月相对热度",
        },
        "period_totals": dict(sorted(period_totals.items())),
        "stage_hotspots": {
            key: value
            for key, value in stage_hotspots.items()
            if key not in {"month", "year"}
        },
        "content_groups": [
            {
                key: group[key]
                for key in ("id", "label", "color", "description", "terms")
            }
            for group in content_groups
        ],
        "content_group_metadata": {
            "row_schema": ["period", "group_id", "topic_count"],
            "term_row_schema": ["period", "group_id", "term", "topic_count"],
            "item_display_rule": {
                "minimum_count": 3,
                "minimum_share": 0.01,
                "absolute_count": 100,
            },
            "excluded_nodes": sorted(GROUP_EXCLUDED_NODES),
            "method": "按关键词与标题、节点语境归类。同一帖子在同一板块只计一次，分别统计命中的关键词。",
        },
        "content_families": [
            {"term": term, "members": list(members)}
            for term, members in content_families.items()
        ],
        "year_shards": year_shards,
        "terms": term_index,
    }
    _remove_stale_json(public_dir, "dynamic-relations-term-*.json", relation_history.files)
    _write_json(public_dir / "dynamic-content-hotspots-index.json", index)
    latest = periods[-1]
    return {
        "periods": len(periods),
        "candidates": len(candidates),
        "terms": len(final_terms),
        "ranking_terms": len(ranking_terms),
        "detail_entity_terms": len(detail_entity_terms),
        "latest_period": latest,
        "latest_terms": [item[0] for item in monthly_rankings[latest][:10]],
        "content_groups": len(content_groups),
        "token_cache_updated": cache_summary["updated"],
        "token_cache_total": cache_summary["total"],
        "token_cache_invalidated": cache_summary["invalidated"],
        "token_cache_invalidation_mode": cache_summary["invalidation_mode"],
    }
