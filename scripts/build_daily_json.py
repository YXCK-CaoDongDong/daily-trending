#!/usr/bin/env python3
"""One-off builder: fetch article text for curated daily news list."""
from __future__ import annotations

import json
import re
import sys
import time
from html import unescape
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from readability import Document

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)
JUNK = re.compile(
    r"页面没有找到|page not found|404 not found|access denied|"
    r"请先登录|sign in to continue|subscribe to read",
    re.I,
)
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"})


def fetch_html(url: str, timeout: int = 35) -> str | None:
    try:
        r = SESSION.get(url, timeout=timeout, allow_redirects=True)
        if r.status_code >= 400:
            return None
        r.encoding = r.apparent_encoding or r.encoding
        return r.text
    except requests.RequestException:
        return None


def extract_text(html: str, url: str) -> str:
    if not html or JUNK.search(html[:5000]):
        return ""
    doc = Document(html)
    summary_html = doc.summary(html_partial=True)
    soup = BeautifulSoup(summary_html, "lxml")
    for tag in soup(["script", "style", "nav", "aside", "footer", "header"]):
        tag.decompose()
    text = unescape(soup.get_text("\n", strip=True))
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    # gov.cn often needs full page
    if len(text) < 120 and "gov.cn" in url:
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one(".pages_content, .article, #UCAP-CONTENT, .content")
        if main:
            text = unescape(main.get_text("\n", strip=True))
            text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if len(text) < 120 and "fmprc.gov.cn" in url:
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one(".news-main, .view-default")
        if main:
            text = unescape(main.get_text("\n", strip=True))
    if len(text) < 120 and "thepaper.cn" in url:
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one(".news_txt, .index_centent, article")
        if main:
            text = unescape(main.get_text("\n", strip=True))
    if len(text) < 120 and "ithome.com" in url:
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one(".post_content, #paragraph")
        if main:
            text = unescape(main.get_text("\n", strip=True))
    if len(text) < 120 and "news.cn" in url:
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one("#detail, .article, .content")
        if main:
            text = unescape(main.get_text("\n", strip=True))
    if len(text) < 120 and "chinanews.com" in url:
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one(".left_zw, .content_desc, #cont_1_1_2")
        if main:
            text = unescape(main.get_text("\n", strip=True))
    if "bbc.com" in url:
        soup = BeautifulSoup(html, "lxml")
        paras = []
        for p in soup.select(
            '[data-component="text-block"] p, article[data-component="article-body"] p, '
            'main article p, div[data-component="text-block"] p'
        ):
            t = p.get_text(strip=True)
            if len(t) > 30:
                paras.append(t)
        bbc_body = "\n\n".join(paras) if paras else ""
        use_bbc = bool(bbc_body) and (
            len(text) < 400
            or text.count(" hrs ago") >= 2
            or (len(bbc_body) > len(text) * 0.5 and len(bbc_body) > 500)
        )
        if use_bbc:
            text = bbc_body
    if len(text) < 120 and "news.un.org" in url:
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one(".story-content, .field-name-body, article")
        if main:
            text = unescape(main.get_text("\n", strip=True))
    if len(text) < 120 and "dw.com" in url:
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one(".rich-text, .longText, article")
        if main:
            text = unescape(main.get_text("\n", strip=True))
    if len(text) < 120 and "aljazeera.com" in url:
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one(".wysiwyg, .article-body, article")
        if main:
            text = unescape(main.get_text("\n", strip=True))
    if len(text) < 120 and ("eeo.com.cn" in url or "wallstreetcn.com" in url):
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one(".article-content, .article__content, .content")
        if main:
            text = unescape(main.get_text("\n", strip=True))
    if len(text) < 120 and "bjd.com.cn" in url:
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one(".article-content, .content, article")
        if main:
            text = unescape(main.get_text("\n", strip=True))
    if len(text) < 120 and "mct.gov.cn" in url:
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one(".content, .TRS_Editor, #zoom")
        if main:
            text = unescape(main.get_text("\n", strip=True))
    if len(text) < 120 and ("stats.gov.cn" in url or "mofcom.gov.cn" in url):
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one(".TRS_Editor, .content, article")
        if main:
            text = unescape(main.get_text("\n", strip=True))
    if len(text) < 120 and "cctv.com" in url:
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one(".content_area, .cnt_bd, article")
        if main:
            text = unescape(main.get_text("\n", strip=True))
    if len(text) > 20000:
        text = text[:20000]
    return text


def title_ok_in_content(title: str, content: str, region: str | None = None) -> bool:
    if not content or len(content) < 80:
        return False
    if region == "international":
        return True
    markers = []
    for token in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z]{4,}", title):
        if token in (
            "关于", "今日", "最新", "报道", "消息", "如何", "为什么", "我国",
            "美国", "发布", "召开", "称", "就", "对", "与", "并", "将",
        ):
            continue
        markers.append(token)
    if len(markers) < 2:
        return True
    cf = content.casefold()
    hits = sum(1 for m in markers[:8] if m.casefold() in cf)
    return hits >= 1


def translate_to_zh(text: str) -> str:
    if not text or re.search(r"[\u4e00-\u9fff]", text):
        if len(re.findall(r"[\u4e00-\u9fff]", text)) > len(text) * 0.3:
            return text
    try:
        from deep_translator import GoogleTranslator

        chunk_size = 4500
        parts: list[str] = []
        t = GoogleTranslator(source="auto", target="zh-CN")
        for i in range(0, len(text), chunk_size):
            parts.append(t.translate(text[i : i + chunk_size]))
            time.sleep(1.2)
        return "\n".join(parts)
    except Exception:
        return text


def enrich_item(item: dict) -> dict:
    url = item.get("url") or ""
    html = fetch_html(url) if url else None
    content = item.get("content") or ""
    region = item.get("region")
    if html:
        extracted = extract_text(html, url)
        if extracted and title_ok_in_content(item["title"], extracted, region):
            content = extracted
        elif extracted and len(extracted) >= 80 and region == "international":
            content = extracted
        elif not content:
            content = ""
    if content and region == "international":
        content = translate_to_zh(content)
    item["content"] = content
    return item


def main() -> int:
    items_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/news_curated.json")
    out_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("data/news_2026-12-29.json")
    raw = json.loads(items_path.read_text(encoding="utf-8"))
    out = []
    for i, row in enumerate(raw, 1):
        row = dict(row)
        row.setdefault("rank_no", i)
        print(f"fetch {row['rank_no']}: {row['title'][:40]}...", flush=True)
        out.append(enrich_item(row))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {len(out)} items to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())