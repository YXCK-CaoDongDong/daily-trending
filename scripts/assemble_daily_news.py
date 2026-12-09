#!/usr/bin/env python3
"""Assemble curated daily JSON with stricter source mix."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("bdn", ROOT / "scripts/build_daily_news.py")
bdn = importlib.util.module_from_spec(spec)
assert spec.loader
spec.loader.exec_module(bdn)

TZ = ZoneInfo("Asia/Shanghai")

RSS_SKIP = re.compile(
    r"EDITORIAL|Top headlines|\(URGENT\)|\(LEAD\)|\(2nd LD\)|PGA Tour|emotional adieu|"
    r"newspapers$|JoongAng Daily|Korea Times|Korea Herald",
    re.I,
)


def intl_from_rss(limit: int = 20) -> list[dict]:
    feeds = [
        ("BBC", "https://feeds.bbci.co.uk/news/world/rss.xml"),
        ("BBC", "https://feeds.bbci.co.uk/news/rss.xml"),
        ("美联社", "https://apnews.com/index.rss"),
        ("卫报", "https://www.theguardian.com/world/rss"),
        ("半岛电视台", "https://www.aljazeera.com/xml/rss/all.xml"),
        ("德国之声", "https://rss.dw.com/rdf/rss-en-world"),
        ("联合国新闻", "https://news.un.org/feed/subscribe/en/news/all/rss.xml"),
        ("NHK", "https://www3.nhk.or.jp/nhkworld/en/news/rss/top.xml"),
    ]
    out: list[dict] = []
    seen: set[str] = set()
    for source, feed in feeds:
        for it in bdn.parse_rss(source, feed):
            if RSS_SKIP.search(it["title"]):
                continue
            k = it["url"]
            if k in seen:
                continue
            seen.add(k)
            out.append(it)
    return out[: limit * 2]


def domestic_candidates() -> list[dict]:
    boards = [
        ("https://tophub.today/n/Q0or6qzo8B", "中国政府网"),
        ("https://tophub.today/n/proPJ9ldq6", "中国政府网"),
        ("https://tophub.today/n/1Vd5Rm5e85", "商务部"),
        ("https://tophub.today/n/VaobMBMeAj", "中央纪委国家监委"),
        ("https://tophub.today/n/YKd6JOqdaP", "国家统计局"),
        ("https://tophub.today/n/wWmoO5Rd4E", "澎湃新闻"),
        ("https://tophub.today/n/Jb0vmloB1G", "百度热点"),
        ("https://tophub.today/n/mproPpoq6O", "知乎热榜"),
        ("https://tophub.today/n/KqndgxeLl9", "微博热搜"),
        ("https://tophub.today/n/4MdAKwLoxD", "证监会"),
        ("https://tophub.today/n/12owqRJdNV", "教育部"),
        ("https://tophub.today/n/3QeLp7Ge7k", "国家应急广播"),
        ("https://tophub.today/n/7GdabXpeQy", "中国地震局"),
    ]
    out: list[dict] = []
    seen: set[str] = set()
    fm = 0
    for url, src in boards:
        for it in bdn.parse_tophub(url, src):
            title = it["title"]
            if "例行记者会" in title:
                fm += 1
                if fm > 2:
                    continue
            key = re.sub(r"\W+", "", title)[:40]
            if key in seen:
                continue
            seen.add(key)
            out.append(it)
    for src, feed in [
        ("IT之家", "https://www.ithome.com/rss/"),
        ("中国新闻网", "https://www.chinanews.com.cn/rss/scroll-news.xml"),
    ]:
        for it in bdn.parse_rss(src, feed):
            it["region"] = "domestic"
            key = re.sub(r"\W+", "", it["title"])[:40]
            if key in seen:
                continue
            seen.add(key)
            out.append(it)
    return out


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("-o", "--output", required=True)
    args = parser.parse_args()

    domestic = domestic_candidates()
    international = intl_from_rss(20)

    domestic.sort(key=bdn.dom_score if hasattr(bdn, "dom_score") else lambda x: 0)
    # re-use dom_score from build via manual definition
    def dom_score(x: dict) -> tuple:
        u = x.get("url") or ""
        has = 0 if u and not bdn.is_bad_url(u) else 1
        pri = 0 if any(h in u for h in ("gov.cn", "thepaper.cn", "news.cn", "chinanews", "mofcom")) else 1
        gossip = 1 if bdn.GOSSIP_RE.search(x["title"]) else 0
        return (gossip, has, pri)

    domestic.sort(key=dom_score)

    picked = domestic[:40] + international[:30]
    merged = []
    d = i = 0
    for it in picked:
        if it["region"] == "domestic" and d < 30:
            merged.append(it)
            d += 1
        elif it["region"] == "international" and i < 20:
            merged.append(it)
            i += 1
        if d >= 30 and i >= 20:
            break
    if d < 30:
        for it in domestic:
            if it not in merged:
                merged.insert(min(d, len(merged)), it)
                d += 1
            if d >= 30:
                break
    if i < 20:
        for it in international:
            if it not in merged:
                merged.append(it)
                i += 1
            if i >= 20:
                break

    items = []
    for n, raw in enumerate(merged[:50], 1):
        print(f"enrich {n}/50: {raw['title'][:55]}", file=sys.stderr)
        row = bdn.enrich_item(dict(raw))
        items.append(
            {
                "rank_no": n,
                "title": row["title"],
                "source": row["source"],
                "region": row["region"],
                "url": row.get("url") or None,
                "content": row.get("content") or None,
            }
        )

    Path(args.output).write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    run_date = datetime.now(TZ).date().isoformat()
    print(f"wrote {len(items)} items for {run_date}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())