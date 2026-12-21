#!/usr/bin/env python3
"""Assemble translated chunks into book/*.md and docs/data/chapter-*.json + manifest.json."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(r"e:\Projects\github_star\physiography-zh")
MANIFEST_SRC = ROOT / "corpus" / "manifest.json"
ZH_CHUNKS_DIR = ROOT / "corpus" / "zh_chunks"
BOOK_DIR = ROOT / "book"
DOCS_DATA_DIR = ROOT / "docs" / "data"

ARTIFACT_ZH_RE = re.compile(
    r"(?:原书页眉|原书页码|原书印张|原书书帖|原书图书馆|原书扫描|扫描噪点|扫描残迹|书帖签记|印张标记|原书第\s*\d+\s*页页|〔页眉|［页眉|\[页眉|（页眉)"
)
ARTIFACT_EN_RE = re.compile(
    r"^(?:"
    r"\d{0,3}\s*PHYSIOGRAPHY\.?\s*(?:\[?CH(?:AP)?\.?.*)?|"
    r"\[?CH(?:AP)?\.?\s*[IVXLCDM0-9l\.]*\]?|"
    r"[IVXLCDM]{1,5}\.?\]\s*[A-Z\s\.,\-\—\'\"\(\)]*\d{0,3}|"
    r"PREFACE[\s,\.]+[ivxlcdmIVXLCDM]{1,6}|"
    r"[ivxlcdmIVXLCDM]{1,6}\s+PREFACE\.?|"
    r"[A-Z]\s*\d|"
    r"[\d\s\.,\-\[\]\(\)IVXLCDMivxlcdm]{1,12}"
    r")$",
    re.IGNORECASE,
)


INLINE_ZH_HEADER_RE = re.compile(
    r"^(?:"
    r"[〔［\[\(（][^〕］\]\)）]{0,40}(?:页眉|页码|印张|书帖|图书馆|扫描)[^〕］\]\)）]{0,40}[〕］\]\)）]\s*|"
    r"[一二三四五六七八九十百\d]+章[］\]\.]\s*[^\d\n]{1,30}\s*\d{1,3}\s*|"
    r"\d{1,3}\s*自然地理学[^\n]{0,25}[］\]]\s*"
    r")+"
)
INLINE_EN_HEADER_RE = re.compile(
    r"^(?:"
    r"\[?(?:CHAP|CH)\.?\s*[IVXLCDM0-9l]+\.?\]?\s*[A-Z][A-Z\s\.\,\-\—\'\"\(\)]{1,50}\s+\d{1,3}\s+|"
    r"[IVXLCDM]{1,5}\.?\]\s*[A-Z][A-Z\s\.\,\-\—\'\"\(\)]{1,50}\s+\d{1,3}\s+|"
    r"\d{1,3}\s+PHYSIOGRAPHY\.?\s*(?:\[?(?:CHAP|CH)\.?\s*[IVXLCDM0-9l]*\.?\]?)?\s+"
    r")+"
)


def clean_inline_headers(p: dict) -> dict:
    p = dict(p)
    zh = INLINE_ZH_HEADER_RE.sub("", p["zh"]).strip()
    zh = re.sub(r"[〔［\[（\(][^〕］\]）\)]{0,40}原书页眉[^〕］\]）\)]{0,40}[〕］\]）\)]", "", zh)
    p["zh"] = zh.strip()
    p["en"] = INLINE_EN_HEADER_RE.sub("", p["en"]).strip()
    return p


def is_scan_artifact(p: dict) -> bool:
    en = p.get("en", "").strip()
    zh = p.get("zh", "").strip()
    if not en and not zh:
        return True
    # Preserve real headings and figure captions
    if "THIRD EDITION" in en.upper():
        return False
    if re.match(r"^Fig\.\s*\d+", en, re.I) and "原书" not in zh:
        return False
    if ARTIFACT_ZH_RE.search(zh) and len(en) < 85:
        return True
    if len(en) < 65 and ARTIFACT_EN_RE.match(en):
        return True
    if len(en) <= 18 and re.search(r"(\[chap|chap\.|二章］|第……章)", en + " " + zh, re.I):
        return True
    return False


def assemble_chapter(ch_meta: dict):
    num = ch_meta["number"]
    en_title = ch_meta["en_title"]
    zh_title = ch_meta["zh_title"]
    chunk_files = sorted(ZH_CHUNKS_DIR.glob(f"c{num:02d}_chunk*.json"))
    if not chunk_files:
        raise FileNotFoundError(f"No translated chunks found for Ch {num:02d}")

    paragraphs = []
    notes = []
    seen_terms = set()
    dropped = 0
    for cf in chunk_files:
        c = json.loads(cf.read_text(encoding="utf-8"))
        for p in c["paragraphs"]:
            if is_scan_artifact(p):
                dropped += 1
                continue
            p = clean_inline_headers(p)
            if not p["zh"]:
                dropped += 1
                continue
            paragraphs.append(p)
        for n in c.get("notes", []):
            term = str(n.get("term", "")).strip()
            note = str(n.get("note", "")).strip()
            if term and note and term not in seen_terms:
                seen_terms.add(term)
                notes.append({"term": term, "note": note})

    zh_chars = sum(len(p["zh"]) for p in paragraphs)

    # Write docs/data/chapter-XX.json
    DOCS_DATA_DIR.mkdir(parents=True, exist_ok=True)
    ch_json = {
        "number": num,
        "en_title": en_title,
        "zh_title": zh_title,
        "paragraph_count": len(paragraphs),
        "zh_chars": zh_chars,
        "paragraphs": paragraphs,
        "notes": notes,
    }
    (DOCS_DATA_DIR / f"chapter-{num:02d}.json").write_text(
        json.dumps(ch_json, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Write book/chapter-XX.md (Chinese only) and book/chapter-XX-bilingual.md
    BOOK_DIR.mkdir(parents=True, exist_ok=True)
    header = f"# 序言\n\n> *Preface*\n" if num == 0 else f"# 第 {num} 章 · {zh_title}\n\n> *Chapter {num}: {en_title}*\n"
    zh_lines = [header]
    bi_lines = [header]
    for p in paragraphs:
        if p.get("kind") == "caption":
            zh_lines.append(f"> {p['zh']}\n")
            bi_lines.append(f"> {p['en']}\n>\n> {p['zh']}\n")
        else:
            zh_lines.append(p["zh"] + "\n")
            bi_lines.append(f"{p['en']}\n\n{p['zh']}\n")

    if notes:
        zh_lines.append("\n## 历史地名与现代视角译注\n")
        bi_lines.append("\n## 历史地名与现代视角译注\n")
        for idx, n in enumerate(notes, 1):
            line = f"{idx}. **{n['term']}**：{n['note']}"
            zh_lines.append(line)
            bi_lines.append(line)

    (BOOK_DIR / f"chapter-{num:02d}.md").write_text("\n".join(zh_lines) + "\n", encoding="utf-8")
    (BOOK_DIR / f"chapter-{num:02d}-bilingual.md").write_text("\n".join(bi_lines) + "\n", encoding="utf-8")
    print(f"[OK] Ch {num:02d} ({zh_title}): {len(paragraphs)} paras | ZH {zh_chars:,} chars | {len(notes)} notes")
    return zh_chars, len(notes)


def main():
    manifest = json.loads(MANIFEST_SRC.read_text(encoding="utf-8"))
    target_nums = [int(a) for a in sys.argv[1:]] if len(sys.argv) > 1 else None

    for ch in manifest["chapters"]:
        if target_nums is None or ch["number"] in target_nums:
            zh_chars, n_notes = assemble_chapter(ch)
            ch["zh_chars"] = zh_chars
            ch["notes_count"] = n_notes

    (DOCS_DATA_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
