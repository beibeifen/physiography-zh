#!/usr/bin/env python3
"""Deep quality audit across all 22 assembled chapters of Huxley's Physiography."""
import json
import re
import sys
from pathlib import Path

DOCS_DATA = Path(__file__).resolve().parent.parent / "docs" / "data"

TERM_CHECKS = [
    (re.compile(r"\bThames\b"), ["泰晤士"]),
    (re.compile(r"\bLondon Bridge\b"), ["伦敦桥"]),
    (re.compile(r"\bGulf Stream\b"), ["墨西哥湾", "湾流"]),
    (re.compile(r"\bVesuvius\b"), ["维苏威"]),
    (re.compile(r"\bEtna\b"), ["埃特纳"]),
    (re.compile(r"\bGlobigerina\b"), ["抱球虫"]),
    (re.compile(r"\bMont Blanc\b"), ["勃朗峰"]),
]


def main():
    files = sorted(DOCS_DATA.glob("chapter-*.json"))
    total_paras = 0
    total_en_words = 0
    total_zh_chars = 0
    issues = []

    for fn in files:
        ch = json.loads(fn.read_text(encoding="utf-8"))
        for p in ch["paragraphs"]:
            pid = p["id"]
            en = p["en"]
            zh = p["zh"]
            total_paras += 1
            total_en_words += len(en.split())
            total_zh_chars += len(zh)

            if not zh.strip():
                issues.append(f"[{pid}] Empty Chinese text")
                continue
            if "\\n" in zh or "\\n" in en:
                issues.append(f"[{pid}] Literal escaped \\n inside text -> {zh[:70]}")
            if re.search(r"[\uFFFD]", zh + en):
                issues.append(f"[{pid}] Unicode replacement char U+FFFD")
            if len(en) > 80 and len(zh) < max(12, len(en) * 0.12):
                issues.append(f"[{pid}] Suspiciously short ZH ({len(zh)} vs EN {len(en)}) -> {zh[:70]}")

            for pat, expected_any in TERM_CHECKS:
                if pat.search(en) and not any(tok in zh for tok in expected_any):
                    issues.append(f"[{pid}] Term /{pat.pattern}/ missing {expected_any} -> {zh[:80]}")

    print("=" * 76)
    print(f"HUXLEY PHYSIOGRAPHY AUDIT: {len(files)} sections | {total_paras:,} paragraphs")
    print(f"English words: {total_en_words:,} | Chinese characters: {total_zh_chars:,}")
    print(f"Total issues flagged: {len(issues)}")
    print("=" * 76)
    for item in issues[:60]:
        print(" -", item)
    if len(issues) > 60:
        print(f" ... and {len(issues) - 60} more.")


    if total_paras == 0:
        print("[ERROR] No chapter files or paragraphs found — refusing to report a false pass.", file=sys.stderr)
        sys.exit(1)
    if issues:
        sys.exit(1)

if __name__ == "__main__":
    main()
