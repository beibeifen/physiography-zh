#!/usr/bin/env python3
"""Assemble translated chunks into book/*.md and docs/data/chapter-*.json + manifest.json.

Handles:
1. Stripping 1892 running headers, page numbers, printer signatures, and scan noise.
2. Extracting original author footnotes (*, ¹, ², †, etc.) out of body text to chapter footer.
3. Attaching extracted 1892 woodcut figure images (fig-001.jpg .. fig-122.jpg) to Fig. captions
   and stripping orphan diagram OCR labels right above captions.
4. Merging paragraphs that were split mid-sentence across 1892 page breaks / inline figures.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(r"e:\Projects\github_star\physiography-zh")
MANIFEST_SRC = ROOT / "corpus" / "manifest.json"
ZH_CHUNKS_DIR = ROOT / "corpus" / "zh_chunks"
FIG_DIR = ROOT / "docs" / "images" / "figures"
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

FOOTNOTE_START_RE = re.compile(r"^(?:[¹²³⁴⁵⁶⁷⁸⁹\*†‡§]|注\s*[1-9]|[\^]?\d+\s+)")
FIG_NUM_ZH_RE = re.compile(r"^图\s*(\d{1,3})\s*[：:．\.\—\-]")
FIG_NUM_EN_RE = re.compile(r"^Fig\.?\s*(\d{1,3})\b", re.IGNORECASE)
ZH_TERMINAL_CHARS = tuple("。！？：；……”』）】》.!?\"'")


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


def is_footnote(p: dict) -> bool:
    zh = p["zh"].strip()
    en = p["en"].strip()
    if p.get("kind") == "caption":
        return False
    if FOOTNOTE_START_RE.match(zh):
        # Avoid matching numbered list items like "1. ..." unless English also starts with *, †, ¹, or "See "/"The word "/"For many"
        if re.match(r"^[¹²³⁴⁵⁶⁷⁸⁹\*†‡§]", zh):
            return True
        if re.match(r"^[¹²³⁴⁵⁶⁷⁸⁹\*†‡§]", en):
            return True
    return False


def is_caption_para(p: dict) -> int:
    """Return figure number (1..122) if this paragraph is a figure caption, else 0."""
    zh = p["zh"].strip()
    en = p["en"].strip()
    m_zh = FIG_NUM_ZH_RE.match(zh)
    if m_zh:
        n = int(m_zh.group(1))
        if 1 <= n <= 122:
            return n
    if p.get("kind") == "caption":
        m_en = FIG_NUM_EN_RE.match(en)
        if m_en:
            n = int(m_en.group(1))
            if 1 <= n <= 122:
                return n
    return 0


def is_orphan_diagram_label(p: dict) -> bool:
    """Detect short non-sentence OCR labels extracted from inside woodcuts (e.g. '北极星', '大熊座')."""
    zh = p["zh"].strip()
    en = p["en"].strip()
    if is_caption_para(p) or is_footnote(p):
        return False
    if "THIRD EDITION" in en.upper() or zh in ("第三版序言", "伦敦", "T. H. H."):
        return False
    # Very short label with no sentence-ending punctuation
    if len(zh) <= 18 and not zh.endswith(ZH_TERMINAL_CHARS) and len(en.split()) <= 5:
        return True
    return False


def assemble_chapter(ch_meta: dict, fig_manifest: dict):
    num = ch_meta["number"]
    en_title = ch_meta["en_title"]
    zh_title = ch_meta["zh_title"]
    chunk_files = sorted(ZH_CHUNKS_DIR.glob(f"c{num:02d}_chunk*.json"))
    if not chunk_files:
        raise FileNotFoundError(f"No translated chunks found for Ch {num:02d}")

    raw_paras = []
    notes = []
    seen_terms = set()
    for cf in chunk_files:
        c = json.loads(cf.read_text(encoding="utf-8"))
        for p in c["paragraphs"]:
            if is_scan_artifact(p):
                continue
            p = clean_inline_headers(p)
            if not p["zh"]:
                continue
            raw_paras.append(p)
        for n in c.get("notes", []):
            term = str(n.get("term", "")).strip()
            note = str(n.get("note", "")).strip()
            if term and note and term not in seen_terms:
                seen_terms.add(term)
                notes.append({"term": term, "note": note})

    # Pass 1: Separate author footnotes and tag figures
    body = []
    footnotes = []
    for p in raw_paras:
        if is_footnote(p):
            footnotes.append({"id": p["id"], "en": p["en"], "zh": p["zh"]})
            continue
        fnum = is_caption_para(p)
        if fnum:
            p["kind"] = "caption"
            p["fig_num"] = fnum
            finfo = fig_manifest.get(str(fnum))
            if finfo and (ROOT / "docs" / finfo["file"]).exists():
                p["fig"] = finfo["file"]
        body.append(p)

    # Pass 2: Drop orphan diagram labels immediately preceding a figure caption (within 4 items)
    cleaned = []
    n_body = len(body)
    for i, p in enumerate(body):
        if is_orphan_diagram_label(p):
            near_fig = any(body[j].get("kind") == "caption" for j in range(max(0, i - 1), min(n_body, i + 5)))
            if near_fig:
                continue
        cleaned.append(p)

    # Pass 3: Merge paragraphs split mid-sentence across 1892 page breaks / inline figures
    # If paragraph A is unfinished prose (no terminal punctuation), and is followed by either
    # another prose paragraph B or [figure caption(s)] + prose paragraph B, merge B into A
    # and place the figure caption cleanly right after the completed paragraph!
    merged = []
    i = 0
    while i < len(cleaned):
        cur = dict(cleaned[i])
        if cur.get("kind") != "caption" and not cur["zh"].endswith(ZH_TERMINAL_CHARS) and len(cur["zh"]) > 18:
            # Look ahead past any intervening captions
            deferred_caps = []
            j = i + 1
            while j < len(cleaned) and cleaned[j].get("kind") == "caption":
                deferred_caps.append(cleaned[j])
                j += 1
            if j < len(cleaned) and cleaned[j].get("kind") != "caption":
                nxt = cleaned[j]
                # Merge nxt into cur
                cur["zh"] = cur["zh"] + nxt["zh"]
                cur["en"] = (cur["en"] + " " + nxt["en"]).strip()
                merged.append(cur)
                merged.extend(deferred_caps)
                i = j + 1
                # Continue merging if still incomplete
                while (
                    i < len(cleaned)
                    and merged[-1].get("kind") != "caption"
                    and not merged[-1]["zh"].endswith(ZH_TERMINAL_CHARS)
                    and cleaned[i].get("kind") != "caption"
                ):
                    merged[-1]["zh"] += cleaned[i]["zh"]
                    merged[-1]["en"] = (merged[-1]["en"] + " " + cleaned[i]["en"]).strip()
                    i += 1
                continue
        merged.append(cur)
        i += 1

    paragraphs = merged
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
        "footnotes": footnotes,
        "notes": notes,
    }
    (DOCS_DATA_DIR / f"chapter-{num:02d}.json").write_text(
        json.dumps(ch_json, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Write book/chapter-XX.md and book/chapter-XX-bilingual.md
    BOOK_DIR.mkdir(parents=True, exist_ok=True)
    header = f"# 序言\n\n> *Preface*\n" if num == 0 else f"# 第 {num} 章 · {zh_title}\n\n> *Chapter {num}: {en_title}*\n"
    zh_lines = [header]
    bi_lines = [header]
    for p in paragraphs:
        if p.get("kind") == "caption":
            if p.get("fig"):
                zh_lines.append(f"![{p['zh']}](../docs/{p['fig']})\n")
                bi_lines.append(f"![{p['zh']}](../docs/{p['fig']})\n")
            zh_lines.append(f"> {p['zh']}\n")
            bi_lines.append(f"> {p['en']}\n>\n> {p['zh']}\n")
        else:
            zh_lines.append(p["zh"] + "\n")
            bi_lines.append(f"{p['en']}\n\n{p['zh']}\n")

    if footnotes:
        zh_lines.append("\n## 原著脚注\n")
        bi_lines.append("\n## 原著脚注\n")
        for fn_item in footnotes:
            zh_lines.append(f"- {fn_item['zh']}")
            bi_lines.append(f"- {fn_item['zh']}  \n  *{fn_item['en']}*")

    if notes:
        zh_lines.append("\n## 历史地名与现代视角译注\n")
        bi_lines.append("\n## 历史地名与现代视角译注\n")
        for idx, n in enumerate(notes, 1):
            line = f"{idx}. **{n['term']}**：{n['note']}"
            zh_lines.append(line)
            bi_lines.append(line)

    (BOOK_DIR / f"chapter-{num:02d}.md").write_text("\n".join(zh_lines) + "\n", encoding="utf-8")
    (BOOK_DIR / f"chapter-{num:02d}-bilingual.md").write_text("\n".join(bi_lines) + "\n", encoding="utf-8")
    figs_attached = sum(1 for p in paragraphs if p.get("fig"))
    print(f"[OK] Ch {num:02d} ({zh_title}): {len(paragraphs)} paras | {figs_attached} figs | {len(footnotes)} footnotes | {len(notes)} notes")
    return zh_chars, len(notes)


def main():
    manifest = json.loads(MANIFEST_SRC.read_text(encoding="utf-8"))
    fig_manifest_path = FIG_DIR / "_manifest.json"
    fig_manifest = json.loads(fig_manifest_path.read_text(encoding="utf-8")) if fig_manifest_path.exists() else {}
    target_nums = [int(a) for a in sys.argv[1:]] if len(sys.argv) > 1 else None

    for ch in manifest["chapters"]:
        if target_nums is None or ch["number"] in target_nums:
            zh_chars, n_notes = assemble_chapter(ch, fig_manifest)
            ch["zh_chars"] = zh_chars
            ch["notes_count"] = n_notes

    (DOCS_DATA_DIR / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
