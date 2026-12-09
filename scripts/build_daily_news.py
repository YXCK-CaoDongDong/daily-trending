#!/usr/bin/env python3
"""Build daily_news JSON from tophub + international RSS (cron helper)."""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from html import unescape
from pathlib import Path
from urllib.parse import quote_plus, urlparse
from zoneinfo import ZoneInfo

import feedparser
import requests
import trafilatura
from bs4 import BeautifulSoup
from deep_translator import GoogleTranslator

TZ = ZoneInfo("Asia/Shanghai")
UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA})

GOSSIP_RE = re.compile(
    r"明星|演员|八卦|恋情|离婚|出轨|综艺|真人秀|追星|吻|婚庆|丈母娘|女婿|"
    r"王者荣耀|原神|崩坏|英雄联盟|游戏皮肤|图透|饭圈|爱豆|成毅|林更新|张佳宁|"
    r"小罗伯特唐尼|刘思慕|戚薇|王一博|刘亦菲|陈赫|颖儿|田栩宁|拜仁欧冠|翻车狂丢|"
    r"删除微信|萌马|命缩力|最惨|天塌|荒谬|捂嘴|人设|到底怕什么|时髦",
    re.I,
)
SUBJECTIVE_RE = re.compile(
    r"怎么看|如何看待|如何评价|意味着什么|怎样解读|你愿意|你觉得|"
    r"言短意长|马上评|探访｜|大学应有的模样|到底该多|惊不惊人|聪明绝顶",
)
BAD_URL_HOST = (
    "tophub.today",
    "weibo.com",
    "zhihu.com",
    "baidu.com",
    "s.weibo.com",
    "google.com",
    "bing.com",
    "duckduckgo.com",
)

TOPHUB_BOARDS = [
    ("https://tophub.today/n/Q0or6qzo8B", "中国政府网"),
    ("https://tophub.today/n/proPJ9ldq6", "中国政府网"),
    ("https://tophub.today/n/3adqZlMeng", "外交部"),
    ("https://tophub.today/n/VaobMBMeAj", "中央纪委国家监委"),
    ("https://tophub.today/n/12owqRJdNV", "教育部"),
    ("https://tophub.today/n/YKd6JOqdaP", "国家统计局"),
    ("https://tophub.today/n/1Vd5Rm5e85", "商务部"),
    ("https://tophub.today/n/4MdAKwLoxD", "证监会"),
    ("https://tophub.today/n/0MdKam4ow1", "第一财经"),
    ("https://tophub.today/n/4Kvx5R0dkx", "21财经"),
    ("https://tophub.today/n/G2me3ndwjq", "华尔街见闻"),
    ("https://tophub.today/n/7GdabXpeQy", "中国地震局"),
    ("https://tophub.today/n/3QeLp7Ge7k", "国家应急广播"),
    ("https://tophub.today/n/1Vd5PbMv85", "中国互联网联合辟谣平台"),
    ("https://tophub.today/n/wWmoO5Rd4E", "澎湃新闻"),
    ("https://tophub.today/n/Q1Vd5Ko85R", "36氪"),
    ("https://tophub.today/n/Jb0vmloB1G", "百度热点"),
    ("https://tophub.today/n/x9ozB4KoXb", "今日头条"),
    ("https://tophub.today/n/mproPpoq6O", "知乎热榜"),
    ("https://tophub.today/n/KqndgxeLl9", "微博热搜"),
]

DOMESTIC_RSS = [
    ("IT之家", "https://www.ithome.com/rss/"),
    ("中国新闻网", "https://www.chinanews.com.cn/rss/scroll-news.xml"),
]

INTL_RSS = [
    ("BBC", "https://feeds.bbci.co.uk/news/world/rss.xml"),
    ("BBC", "https://feeds.bbci.co.uk/news/rss.xml"),
    ("美联社", "https://apnews.com/index.rss"),
    ("卫报", "https://www.theguardian.com/world/rss"),
    ("半岛电视台", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("德国之声", "https://rss.dw.com/rdf/rss-en-world"),
    ("联合国新闻", "https://news.un.org/feed/subscribe/en/news/all/rss.xml"),
    ("NHK", "https://www3.nhk.or.jp/nhkworld/en/news/rss/top.xml"),
    ("韩联社", "https://en.yna.co.kr/RSS/news.xml"),
]

NEWS_SEARCH_SITES = (
    "chinanews.com.cn",
    "news.cn",
    "thepaper.cn",
    "caixin.com",
    "gmw.cn",
    "cctv.com",
    "jiemian.com",
    "yicai.com",
    "ithome.com",
)


def is_bad_url(url: str | None) -> bool:
    if not url:
        return True
    host = (urlparse(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return any(host == h or host.endswith("." + h) for h in BAD_URL_HOST)


def clean_title(t: str) -> str:
    t = re.sub(r"\s*\d+\s*万热度\s*$", "", t.strip())
    t = re.sub(r"\s*\d+\s*万\s*$", "", t)
    t = re.sub(r"^[|｜]\s*", "", t)
    return t.strip()


def should_skip_title(title: str) -> bool:
    if len(title) < 8:
        return True
    if re.search(r"新闻早报|微博、微信|早报$", title):
        return True
    if GOSSIP_RE.search(title):
        return True
    if SUBJECTIVE_RE.search(title):
        return True
    if title.endswith("？") and any(
        x in title for x in ("如何", "怎样", "为什么", "怎么看", "意味着什么")
    ):
        return True
    return False


def fetch_html(url: str, timeout: int = 25) -> str | None:
    try:
        r = SESSION.get(url, timeout=timeout)
        if r.status_code != 200:
            return None
        r.encoding = r.apparent_encoding or "utf-8"
        return r.text
    except requests.RequestException:
        return None


def parse_tophub(url: str, default_source: str) -> list[dict]:
    html = fetch_html(url)
    if not html:
        return []
    soup = BeautifulSoup(html, "lxml")
    out: list[dict] = []
    seen: set[str] = set()
    for a in soup.select("table tr td a[href]"):
        href = (a.get("href") or "").strip()
        title = clean_title(a.get_text(" ", strip=True))
        if not title or len(title) < 6:
            continue
        if should_skip_title(title):
            continue
        key = title[:40]
        if key in seen:
            continue
        seen.add(key)
        item = {
            "title": title,
            "source": default_source,
            "region": "domestic",
            "url": href if not is_bad_url(href) else None,
        }
        out.append(item)
    return out


def parse_rss(source: str, feed_url: str) -> list[dict]:
    try:
        parsed = feedparser.parse(
            feed_url, request_headers={"User-Agent": UA}
        )
    except Exception:
        return []
    out: list[dict] = []
    for entry in parsed.entries[:40]:
        title = clean_title(entry.get("title", ""))
        link = entry.get("link") or ""
        if not title or should_skip_title(title):
            continue
        if is_bad_url(link):
            continue
        out.append(
            {
                "title": title,
                "source": source,
                "region": "international",
                "url": link,
            }
        )
    return out


def ddg_find_article(title: str) -> str | None:
    q = title[:60]
    for site in NEWS_SEARCH_SITES[:5]:
        query = f"site:{site} {q}"
        url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
        html = fetch_html(url)
        if not html:
            continue
        soup = BeautifulSoup(html, "lxml")
        for a in soup.select("a.result__a"):
            href = a.get("href") or ""
            if "uddg=" in href:
                m = re.search(r"uddg=([^&]+)", href)
                if m:
                    from urllib.parse import unquote

                    href = unquote(m.group(1))
            if is_bad_url(href):
                continue
            host = urlparse(href).hostname or ""
            if site.split(".")[0] in host:
                return href
        time.sleep(0.4)
    return None


JUNK_BODY = re.compile(
    r"page not found|404|页面没有找到|access denied|sign in to continue|"
    r"subscribe to read|cookie",
    re.I,
)


def extract_gov_cn(html: str) -> str | None:
    soup = BeautifulSoup(html, "lxml")
    node = soup.select_one(".pages_content") or soup.select_one("#UCAP-CONTENT")
    if not node:
        return None
    return node.get_text("\n", strip=True)


def extract_content(url: str, title: str) -> str | None:
    html = fetch_html(url)
    if not html or JUNK_BODY.search(html[:2000]):
        return None
    host = (urlparse(url).hostname or "").lower()
    if "gov.cn" in host:
        text = extract_gov_cn(html)
    elif "mofcom.gov.cn" in host:
        soup = BeautifulSoup(html, "lxml")
        node = soup.select_one(".art-con") or soup.select_one(".TRS_Editor")
        text = node.get_text("\n", strip=True) if node else None
    else:
        text = trafilatura.extract(html, include_comments=False, include_tables=False)
        if not text:
            soup = BeautifulSoup(html, "lxml")
            for sel in (
                ".pages_content",
                ".article",
                "#content",
                ".content",
                "article",
            ):
                node = soup.select_one(sel)
                if node:
                    text = node.get_text("\n", strip=True)
                    break
    if not text:
        return None
    text = re.sub(r"\n{3,}", "\n\n", text.strip())
    min_len = 50 if any(x in host for x in ("gov.cn", "mofcom.gov.cn", "ccdi.gov.cn")) else 80
    if len(text) < min_len:
        return None
    if JUNK_BODY.search(text[:500]):
        return None
    markers = [
        m
        for m in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z]{4,}", title)
        if m not in ("中国", "美国", "网友", "媒体", "报道", "今日", "最新", "发布")
    ]
    if markers and "gov.cn" not in host:
        if not any(m.lower() in text.lower() for m in markers[:3]):
            return None
    return text[:20000]


def page_title_from_html(html: str) -> str | None:
    soup = BeautifulSoup(html, "lxml")
    h1 = soup.find("h1")
    if h1:
        t = h1.get_text(strip=True)
        if len(t) > 6:
            return t
    t = soup.title.string if soup.title and soup.title.string else None
    return t.strip() if t else None


_translator = GoogleTranslator(source="auto", target="zh-CN")


def translate_text(text: str, chunk: int = 4500) -> str:
    if not text:
        return text
    if re.search(r"[\u4e00-\u9fff]{50,}", text[:800]):
        return text
    parts: list[str] = []
    for i in range(0, len(text), chunk):
        piece = text[i : i + chunk]
        for attempt in range(3):
            try:
                parts.append(_translator.translate(piece))
                break
            except Exception:
                time.sleep(1.5 * (attempt + 1))
        else:
            parts.append(piece)
        time.sleep(0.3)
    return "".join(parts)


def translate_title(title: str) -> str:
    if re.search(r"[\u4e00-\u9fff]{4,}", title):
        return title
    try:
        return _translator.translate(title)
    except Exception:
        return title


def source_from_url(url: str, fallback: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    mapping = {
        "gov.cn": "中国政府网",
        "news.cn": "新华网",
        "people.com.cn": "人民网",
        "chinanews.com.cn": "中国新闻网",
        "thepaper.cn": "澎湃新闻",
        "caixin.com": "财新网",
        "bbc.co.uk": "BBC",
        "bbc.com": "BBC",
        "apnews.com": "美联社",
        "theguardian.com": "卫报",
        "aljazeera.com": "半岛电视台",
        "dw.com": "德国之声",
        "un.org": "联合国新闻",
        "nhk.or.jp": "NHK",
        "yna.co.kr": "韩联社",
        "reuters.com": "路透社",
    }
    for key, name in mapping.items():
        if key in host:
            return name
    return fallback


def collect_candidates() -> tuple[list[dict], list[dict]]:
    domestic: list[dict] = []
    international: list[dict] = []
    seen_t: set[str] = set()

    def add(item: dict, bucket: list[dict]) -> None:
        t = item["title"]
        k = re.sub(r"\W+", "", t)[:50]
        if k in seen_t:
            return
        seen_t.add(k)
        bucket.append(item)

    for board_url, src in TOPHUB_BOARDS:
        for it in parse_tophub(board_url, src):
            add(it, domestic)

    for src, feed in DOMESTIC_RSS:
        for it in parse_rss(src, feed):
            it["region"] = "domestic"
            add(it, domestic)

    for src, feed in INTL_RSS:
        for it in parse_rss(src, feed):
            add(it, international)

    return domestic, international


def enrich_item(item: dict) -> dict:
    url = item.get("url")
    title = item["title"]
    region = item["region"]
    if not url or is_bad_url(url):
        found = ddg_find_article(title)
        if found:
            url = found
            item["url"] = url
            item["source"] = source_from_url(url, item["source"])
    content = None
    if url and not is_bad_url(url):
        html = fetch_html(url)
        if html:
            pt = page_title_from_html(html)
            if pt and region == "domestic" and len(pt) >= len(title):
                item["title"] = clean_title(pt)
                title = item["title"]
        raw = extract_content(url, title)
        if raw:
            if region == "international":
                title_zh = translate_title(title)
                content = translate_text(raw)
                item["title"] = title_zh
            else:
                content = raw if re.search(r"[\u4e00-\u9fff]", raw) else translate_text(raw)
    item["content"] = content or ""
    item["url"] = url or ""
    return item


def build(run_date: str, domestic_n: int = 30, intl_n: int = 20) -> list[dict]:
    domestic, international = collect_candidates()
    def dom_score(x: dict) -> tuple:
        u = x.get("url") or ""
        has = 0 if u and not is_bad_url(u) else 1
        pri = 0 if any(h in u for h in ("gov.cn", "thepaper.cn", "news.cn", "chinanews")) else 1
        return (has, pri, -len(x["title"]))

    domestic.sort(key=dom_score)
    international.sort(key=lambda x: (0 if x.get("url") else 1, len(x.get("url") or "")))

    picked_dom = domestic[: domestic_n * 2][:domestic_n]
    while len(picked_dom) < domestic_n and len(domestic) > len(picked_dom):
        for it in domestic:
            if it not in picked_dom:
                picked_dom.append(it)
            if len(picked_dom) >= domestic_n:
                break

    picked_intl = international[: intl_n * 2][:intl_n]
    while len(picked_intl) < intl_n and len(international) > len(picked_intl):
        for it in international:
            if it not in picked_intl:
                picked_intl.append(it)
            if len(picked_intl) >= intl_n:
                break

    merged = picked_dom[:domestic_n] + picked_intl[:intl_n]
    items: list[dict] = []
    for i, raw in enumerate(merged, start=1):
        print(f"enrich {i}/{len(merged)}: {raw['title'][:50]}...", file=sys.stderr)
        row = enrich_item(dict(raw))
        items.append(
            {
                "rank_no": i,
                "title": row["title"],
                "source": row["source"],
                "region": row["region"],
                "url": row.get("url") or None,
                "content": row.get("content") or None,
            }
        )
        time.sleep(0.2)
    return items


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", help="YYYY-MM-DD")
    parser.add_argument("-o", "--output", required=True)
    args = parser.parse_args()
    run_date = args.date or datetime.now(TZ).date().isoformat()
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    items = build(run_date)
    out_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {len(items)} items to {out_path} for {run_date}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())