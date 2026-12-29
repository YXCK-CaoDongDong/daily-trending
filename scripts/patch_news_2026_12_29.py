#!/usr/bin/env python3
"""Patch news_2026-12-29.json: domestic refetch + intl EN->zh-CN."""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_daily_json import (  # noqa: E402
    fetch_html,
    extract_text,
    translate_to_zh,
    SESSION,
)
from bs4 import BeautifulSoup

DATA = Path(__file__).resolve().parents[1] / "data" / "news_2026-12-29.json"

DOMESTIC_URLS: dict[int, str] = {
    9: "http://www.chinanews.com.cn/gn/2026/12-27/10755664.shtml",
    11: "https://www.chinanews.com.cn/gn/2026/12-28/10756063.shtml",
    30: "https://www.thepaper.cn/newsDetail_forward_34804350",
}

DOMESTIC_REFETCH: set[int] = {9, 10, 11, 19, 22, 24, 25, 30}

ZH_POST = (
    (r"\bDonald Trump\b", "特朗普"),
    (r"\bTrump\b", "特朗普"),
    (r"\bUnited Nations\b", "联合国"),
    (r"\bUN Secretary-General\b", "联合国秘书长"),
    (r"\bUN\b", "联合国"),
    (r"\bCuba\b", "古巴"),
    (r"\bCuban\b", "古巴"),
    (r"\bFinland\b", "芬兰"),
    (r"\bFinnish\b", "芬兰"),
    (r"\bRussia\b", "俄罗斯"),
    (r"\bRussian\b", "俄罗斯"),
    (r"\bUkraine\b", "乌克兰"),
    (r"\bNATO\b", "北约"),
    (r"\bSerbia\b", "塞尔维亚"),
    (r"\bSudan\b", "苏丹"),
    (r"\bEthiopia\b", "埃塞俄比亚"),
    (r"\bCameroon\b", "喀麦隆"),
    (r"\bSingapore\b", "新加坡"),
    (r"\bJapan\b", "日本"),
    (r"\bAfghanistan\b", "阿富汗"),
    (r"\bEcuador\b", "厄瓜多尔"),
    (r"\bMacron\b", "马克龙"),
    (r"\bPutin\b", "普京"),
    (r"\bGuterres\b", "古特雷斯"),
    (r"\bSchumer\b", "舒默"),
    (r"\bMegaspeed\b", "Megaspeed"),
    (r"\bNvidia\b", "英伟达"),
)


def is_english_content(text: str) -> bool:
    if not text:
        return False
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    latin_words = len(re.findall(r"[A-Za-z]{3,}", text))
    return cjk < max(80, len(text) * 0.08) and latin_words > 15


def clean_domestic(text: str) -> str:
    text = re.sub(r"更多精彩内容请进入[^\n]+\n?", "", text)
    text = re.sub(r"【编辑:[^】]+】\s*", "", text)
    text = re.sub(r"发表评论[\s\S]*", "", text)
    text = re.sub(r"文明上网理性发言[\s\S]*", "", text)
    text = re.sub(r"分享到：\s*", "", text)
    text = re.sub(r"(大字体|小字体)\s*", "", text)
    lines = [ln.strip() for ln in text.splitlines()]
    drop = {
        "中国新闻网",
        "中新网",
        "来源：",
        "来源:",
        "责任编辑：",
        "作者：",
    }
    out: list[str] = []
    for ln in lines:
        if not ln or ln in drop or re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", ln):
            continue
        if re.fullmatch(r"\d{4}年\d{1,2}月\d{1,2}日.*来源.*", ln):
            continue
        out.append(ln)
    text = "\n".join(out)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def fetch_body(url: str, rank: int | None = None) -> str:
    html = fetch_html(url)
    if not html:
        return ""
    if rank == 10 and "bjd.com.cn" in url:
        soup = BeautifulSoup(html, "lxml")
        main = soup.select_one(".article-content")
        if main:
            text = main.get_text("\n", strip=True)
            return re.sub(r"\n{3,}", "\n\n", text).strip()
    return extract_text(html, url)


def polish_zh(text: str) -> str:
    for pat, rep in ZH_POST:
        text = re.sub(pat, rep, text, flags=re.I)
    return text


def trim_translation(text: str, src_len: int) -> str:
    if src_len < 600:
        return text
    if len(text) > 2000:
        # keep full paragraphs up to 2000 chars
        parts: list[str] = []
        total = 0
        for para in text.split("\n\n"):
            if total + len(para) + 2 > 2000 and parts:
                break
            parts.append(para)
            total += len(para) + 2
        text = "\n\n".join(parts)
    if len(text) < 400 and src_len > 800:
        text = text  # keep best effort
    return text.strip()


def main() -> int:
    items = json.loads(DATA.read_text(encoding="utf-8"))
    intl_translated = 0
    domestic_filled = 0
    still_empty: list[int] = []

    for item in items:
        rank = item["rank_no"]
        if item.get("region") == "domestic" and rank in DOMESTIC_REFETCH:
            url = DOMESTIC_URLS.get(rank, item["url"])
            item["url"] = url
            body = fetch_body(url, rank)
            body = clean_domestic(body)
            if len(body) >= 80:
                item["content"] = body
                domestic_filled += 1
            elif len(body) > len(item.get("content") or ""):
                item["content"] = body
            time.sleep(0.3)

        elif item.get("region") == "international":
            url = item.get("url") or ""
            content = item.get("content") or ""
            if url and (not content or is_english_content(content)):
                html = fetch_html(url)
                if html:
                    extracted = extract_text(html, url)
                    if extracted and len(extracted) > len(content):
                        content = extracted
            if content and is_english_content(content):
                src_len = len(content)
                zh = translate_to_zh(content)
                zh = polish_zh(zh)
                zh = trim_translation(zh, src_len)
                if zh and not is_english_content(zh):
                    item["content"] = zh
                    intl_translated += 1
                time.sleep(0.5)

    for item in items:
        c = item.get("content") or ""
        if len(c) < 80:
            still_empty.append(item["rank_no"])

    DATA.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"intl_translated={intl_translated}")
    print(f"domestic_filled={domestic_filled}")
    print(f"still_empty={still_empty}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())