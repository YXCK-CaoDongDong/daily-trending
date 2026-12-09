#!/usr/bin/env python3
"""Translate international title/content to Chinese using MyMemory fallback."""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

from deep_translator import GoogleTranslator, MyMemoryTranslator


def has_zh(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]{4,}", text or ""))


def translate_piece(text: str) -> str:
    if not text or has_zh(text):
        return text
    chunk = 4500
    parts: list[str] = []
    mem = MyMemoryTranslator(source="en-US", target="zh-CN")
    goog = GoogleTranslator(source="auto", target="zh-CN")
    for i in range(0, len(text), chunk):
        piece = text[i : i + chunk]
        for tr in (mem, goog):
            try:
                parts.append(tr.translate(piece))
                break
            except Exception:
                time.sleep(0.5)
        else:
            parts.append(piece)
        time.sleep(0.25)
    return "".join(parts)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("json_path")
    args = p.parse_args()
    path = Path(args.json_path)
    items = json.loads(path.read_text(encoding="utf-8"))
    for row in items:
        if row.get("region") != "international":
            continue
        if not has_zh(row.get("title", "")):
            row["title"] = translate_piece(row["title"])
        if row.get("content") and not has_zh(row["content"]):
            row["content"] = translate_piece(row["content"])
    path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"translated international fields in {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())