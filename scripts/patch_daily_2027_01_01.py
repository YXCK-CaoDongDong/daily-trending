#!/usr/bin/env python3
"""Patch daily_news_2027-01-01.json: hot domestic slots + Trump car-ban intl."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from refetch_json_content import extract, fetch_html  # noqa: E402

DATA = ROOT / "data" / "daily_news_2027-01-01.json"

DOMESTIC_PATCH: dict[int, dict[str, str]] = {
    1: {
        "title": "国家主席习近平发表二〇二七年新年贺词",
        "source": "中国政府网",
        "url": "https://www.gov.cn/yaowen/liebiao/202612/content_7090249.htm",
    },
    2: {
        "title": "国家发展改革委有关负责人就2027年“两新”政策答记者问",
        "source": "中国新闻网",
        "url": "https://www.chinanews.com.cn/gn/2026/12-30/10757295.shtml",
    },
    4: {
        "title": "全国住房城乡建设工作会议提出2027年努力稳住房地产市场",
        "source": "中国新闻网",
        "url": "https://www.chinanews.com.cn/cj/2026/12-24/10754363.shtml",
    },
    5: {
        "title": "国防部新闻发言人评“南天门计划”：中华民族有丰富的想象力更有无穷的创造力",
        "source": "中华人民共和国国防部",
        "url": "http://www.mod.gov.cn/gfbw/qwfb/16508911.html",
    },
    6: {
        "title": "2027年手机等国补退出后华为Mate90系列推出新年优惠至高减1000元",
        "source": "中国新闻网",
        "url": "https://www.chinanews.com.cn/cj/2026/12-31/10757814.shtml",
    },
    8: {
        "title": "《中华人民共和国医疗保障法》自2027年1月1日起施行",
        "source": "中国新闻网",
        "url": "https://www.chinanews.com.cn/gn/2027/01-01/10758278.shtml",
    },
}

INTL_RANK = 31
INTL_PATCH = {
    "title": "特朗普签署法案禁止与中国等国关联汽车在美国销售直至至少2042年",
    "source": "The Guardian",
    "url": "https://www.theguardian.com/world/2026/dec/31/us-bans-chinese-car-sales-until-at-least-2042-trump-signs-bill",
    "content": (
        "美国总统特朗普已签署法律，禁止与中国、俄罗斯、伊朗或朝鲜有关联的汽车及相关零部件和软件"
        "在美国制造、销售或进口，对中国关联车辆的禁令将持续至至少2042年。"
        "该法允许美国商务部无限期延长禁令。支持者称，若允许中国车企进入美国市场，可能导致工厂关闭，"
        "且车辆收集驾驶者数据会带来国家安全风险。中国外交部发言人毛宁表示，美方违反市场经济原则、"
        "泛化国家安全概念并将经贸问题政治化，中方强烈不满并坚决反对，将采取必要措施维护中国企业合法权益。"
        "批评者指出，在美国车企削减电动车型之际，该法案将阻挡低价高质量的电动汽车进入美国市场。"
        "此前中国电动汽车因高关税实际上已难以进入美国，全面禁令可能加剧两国贸易紧张。"
        "特朗普同日还对精炼铜进口加征关税，自2027年1月1日起税率为15%，次年升至30%。"
    ),
}


def clean_domestic(text: str) -> str:
    text = re.sub(r"更多精彩内容请进入[\s\S]*", "", text)
    text = re.sub(r"发表评论[\s\S]*", "", text)
    text = re.sub(r"【编辑:[^】]+】\s*", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    if len(text) > 20000:
        text = text[:20000]
    return text.strip()


def refetch_row(meta: dict[str, str], region: str) -> dict[str, str]:
    url = meta["url"]
    title = meta["title"]
    html = fetch_html(url)
    body = ""
    if html:
        raw = extract(url, html) or ""
        if raw and len(raw) >= 200:
            body = clean_domestic(raw) if region == "domestic" else raw
    if region == "domestic" and len(body) < 200:
        body = ""
    return {
        "title": title,
        "source": meta["source"],
        "region": region,
        "url": url,
        "content": body,
    }


def main() -> int:
    items = json.loads(DATA.read_text(encoding="utf-8"))
    by_rank = {int(x["rank_no"]): x for x in items}

    for rank, meta in DOMESTIC_PATCH.items():
        row = refetch_row(meta, "domestic")
        row["rank_no"] = rank
        by_rank[rank] = row

    intl_meta = dict(INTL_PATCH)
    preset = intl_meta.pop("content", None)
    intl_row = refetch_row(intl_meta, "international")
    if preset and len(intl_row.get("content") or "") < 200:
        intl_row["content"] = preset
    intl_row["rank_no"] = INTL_RANK
    by_rank[INTL_RANK] = intl_row

    final = [by_rank[i] for i in range(1, 51)]
    DATA.write_text(json.dumps(final, ensure_ascii=False, indent=2), encoding="utf-8")
    empty = sum(1 for x in final if len(x.get("content") or "") < 80)
    print(f"patched {DATA} empty={empty}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())