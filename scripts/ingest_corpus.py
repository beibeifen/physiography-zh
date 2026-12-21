#!/usr/bin/env python3
"""Ingest Huxley's Physiography (1892 Appleton / Macmillan text) into chapter JSON files."""
import json
import re
from pathlib import Path

SRC = Path(r"C:\Users\yuanrun\.gemini\antigravity\brain\fcb26823-d176-4e0e-bf89-33c8e8bfb24d\scratch\huxley_physiography_1892.txt")
OUT_DIR = Path(r"e:\Projects\github_star\physiography-zh\corpus\en")
MANIFEST = Path(r"e:\Projects\github_star\physiography-zh\corpus\manifest.json")

# Verified 1-based start line numbers from huxley_physiography_1892.txt
CHAPTERS = [
    (0, "Preface", "序言", 95, 274),
    (1, "The Thames", "泰晤士河", 727, 1490),
    (2, "Springs", "泉水", 1491, 2173),
    (3, "Rain and Dew", "雨与露", 2174, 2862),
    (4, "The Crystallisation of Water: Snow and Ice", "水的结晶：雪与冰", 2863, 3258),
    (5, "Evaporation", "蒸发", 3259, 3600),
    (6, "The Atmosphere", "大气层", 3601, 4799),
    (7, "The Chemical Composition of Pure Water", "纯水的化学组成", 4800, 5323),
    (8, "The Chemical Composition of Natural Waters", "天然水的化学组成", 5324, 5922),
    (9, "The Work of Rain and Rivers", "雨与河流的造地作用", 5923, 6609),
    (10, "Ice and Its Work", "冰川及其作用", 6610, 7171),
    (11, "The Sea and Its Work", "海洋及其作用", 7172, 7883),
    (12, "Earthquakes and Volcanoes", "地震与火山", 7884, 8564),
    (13, "Slow Movements of the Land", "陆地的缓慢升降", 8565, 9029),
    (14, "Living Matter and Deposits Formed by Plants", "生命物质与植物沉积", 9030, 10174),
    (15, "The Formation of Land by Animal Agencies — Coral Land", "动物营力造陆：珊瑚岛礁", 10175, 10688),
    (16, "The Formation of Land by Animal Agencies — Foraminiferal Land", "动物营力造陆：有孔虫与白垩岩", 10689, 11140),
    (17, "The Geological Structure of the Basin of the Thames", "泰晤士河盆地的地质构造", 11141, 12220),
    (18, "The Distribution of Land and Water", "海陆分布", 12221, 12884),
    (19, "The Figure of the Earth — Construction of Maps", "地球的形状与地图绘制", 12885, 13644),
    (20, "The Movements of the Earth", "地球的运动", 13645, 14596),
    (21, "The Sun", "太阳", 14597, 15309),
]

RUNNING_HEADER_RE = re.compile(
    r"^(?:"
    r"(?:CHAP\.\s*[IVXLCDM0-9l]+\.?\s*)?[A-Z0-9\s\.\,\-\—\'\"\(\)]{3,65}\s+\d{1,3}|"
    r"\d{1,3}\s+[A-Z][A-Z\s\.\,\-\—\'\"\(\)]{2,65}|"
    r"[ivxlcdmIVXLCDM]{1,6}\s+PREFACE\.?|"
    r"PREFACE\.?\s+[ivxlcdmIVXLCDM]{1,6}|"
    r"PHYSIOGRAPHY\.?\s*(?:\[CHAP\..*\])?|"
    r"\[CHAP\.\s*[IVXLCDM0-9l]+\.?|"
    r"\d{1,3}"
    r")$"
)

FIG_CAPTION_RE = re.compile(r"^Fig\.\s*\d+\.?", re.IGNORECASE)


def is_running_header(line: str) -> bool:
    s = re.sub(r"\s+", " ", line).strip()
    if not s:
        return False
    if len(s) <= 4 and re.match(r"^[0-9ivxlcdmIVXLCDM\.]+$", s):
        return True
    if RUNNING_HEADER_RE.match(s):
        # Avoid stripping real short prose sentences with lowercase words
        letters = [c for c in s if c.isalpha()]
        if not letters:
            return True
        upper_ratio = sum(1 for c in letters if c.isupper()) / len(letters)
        if upper_ratio > 0.72 or "CHAP." in s or "PHYSIOGRAPHY" in s or "PREFACE" in s:
            return True
    return False


def clean_inline_ocr(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    # Fix common spacing around punctuation from DjVu OCR
    text = re.sub(r"\s+([,;:\.\?\!])", r"\1", text)
    text = re.sub(r'"\s+', '"', text)
    text = re.sub(r'\s+"', ' "', text)
    text = text.replace("tlie ", "the ").replace("Tlie ", "The ")
    text = text.replace("wliich", "which").replace("wliat", "what")
    return text


def parse_section(lines, num: int):
    # Skip chapter header lines at top of section
    start_idx = 0
    for i in range(min(12, len(lines))):
        s = re.sub(r"\s+", " ", lines[i]).strip()
        if not s:
            start_idx = i + 1
            continue
        if (
            s.startswith("CHAPTER")
            or s == "PREFACE."
            or (sum(1 for c in s if c.isupper()) > 0.75 * max(1, sum(1 for c in s if c.isalpha())) and len(s) < 95)
        ):
            start_idx = i + 1
        else:
            break

    body_lines = lines[start_idx:]

    # Group into raw blocks separated by blank lines, ignoring running headers
    blocks = []
    cur = []
    for raw in body_lines:
        s = re.sub(r"\s+", " ", raw).strip()
        if not s:
            if cur:
                blocks.append(cur)
                cur = []
            continue
        if is_running_header(s):
            continue
        cur.append(s)
    if cur:
        blocks.append(cur)

    # Join lines inside each block, fixing hyphenation across line breaks
    joined_blocks = []
    for blk in blocks:
        acc = ""
        for line in blk:
            if not acc:
                acc = line
            elif acc.endswith("-") and not acc.endswith("--") and line and line[0].islower():
                acc = acc[:-1] + line
            else:
                acc = acc + " " + line
        acc = clean_inline_ocr(acc)
        if not acc:
            continue
        # Drop pure stray OCR noise (1-3 non-word chars)
        if len(acc) <= 3 and not any(c.isalnum() for c in acc):
            continue
        joined_blocks.append(acc)

    # Merge blocks that were split purely by a page break (no terminal punctuation & next starts lowercase)
    merged = []
    for blk in joined_blocks:
        if (
            merged
            and not FIG_CAPTION_RE.match(blk)
            and not FIG_CAPTION_RE.match(merged[-1])
            and not merged[-1].endswith((".", "!", "?", '"', "”", ":", ";"))
            and blk[0].islower()
        ):
            if merged[-1].endswith("-") and not merged[-1].endswith("--"):
                merged[-1] = merged[-1][:-1] + blk
            else:
                merged[-1] = merged[-1] + " " + blk
        else:
            merged.append(blk)

    paragraphs = []
    for idx, text in enumerate(merged, 1):
        kind = "caption" if FIG_CAPTION_RE.match(text) else "p"
        paragraphs.append({
            "id": f"c{num:02d}-p{idx:03d}",
            "kind": kind,
            "en": text,
        })
    return paragraphs


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    all_lines = SRC.read_text(encoding="utf-8", errors="replace").splitlines()
    manifest = {
        "book_title_en": "Physiography: An Introduction to the Study of Nature",
        "book_title_zh": "自然地理学：自然研究导论",
        "author_en": "Thomas Henry Huxley",
        "author_zh": "T·H·赫胥黎",
        "edition": "1892 (Appleton / Macmillan Authorized Edition; first published 1877)",
        "license_source": "Public Domain (1892)",
        "license_translation": "CC BY-SA 4.0",
        "chapters": [],
    }
    total_paras = 0
    total_words = 0
    for num, en_title, zh_title, l_start, l_end in CHAPTERS:
        sec_lines = all_lines[l_start - 1 : l_end]
        paras = parse_section(sec_lines, num)
        words = sum(len(p["en"].split()) for p in paras)
        total_paras += len(paras)
        total_words += words
        out_file = OUT_DIR / f"chapter-{num:02d}.json"
        out_file.write_text(
            json.dumps(
                {
                    "number": num,
                    "en_title": en_title,
                    "zh_title": zh_title,
                    "word_count": words,
                    "paragraph_count": len(paras),
                    "paragraphs": paras,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        manifest["chapters"].append({
            "number": num,
            "en_title": en_title,
            "zh_title": zh_title,
            "word_count": words,
            "paragraph_count": len(paras),
        })
        print(f"Ch {num:02d} ({zh_title}): {len(paras)} paras | {words} words")
    manifest["total_paragraphs"] = total_paras
    manifest["total_words"] = total_words
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"TOTAL: {len(CHAPTERS)} sections | {total_paras} paras | {total_words:,} words")


if __name__ == "__main__":
    main()
