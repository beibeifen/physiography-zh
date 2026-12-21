#!/usr/bin/env python3
"""Assemble translated chunks into book/*.md and docs/data/chapter-*.json + manifest.json.

Handles:
1. Stripping 1892 running headers, page numbers, printer signatures, and inline scan brackets.
2. Extracting original author footnotes (*, ¹, ², †, etc.) out of body text to chapter marginalia.
3. Attaching extracted 1892 woodcut figure images (fig-001.jpg .. fig-122.jpg) to Fig. captions
   and stripping orphan diagram OCR labels right above captions.
4. Merging paragraphs split mid-sentence across 1892 page breaks / inline figures.
5. Deduplicating repetitive imperial-unit notes per chapter and computing exact in-text
   anchor paragraph IDs + matched terms for 100% of chapter notes.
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
    r"(?:原书页眉|原书页码|原书页脚|原书印张|原书书帖|原书图书馆|原书扫描|扫描噪点|扫描残迹|书帖签记|印张标记|印张号|原书第\s*\d+\s*页页|〔页眉|［页眉|\[页眉|（页眉|〔图\s*\d+\s*标注〕)"
)
ARTIFACT_EN_RE = re.compile(
    r"^(?:"
    r"\d{0,3}\s*PHYSIOGRAPHY\.?\s*(?:\[?CH(?:AP)?\.?.*)?|"
    r"\[?CH(?:AP)?\.?\s*[IVXLCDM0-9l\.]*\]?|"
    r"[IVXLCDM]{1,5}\.?\]\s*[A-Z\s\.,\-\—\'\"\(\)]*\d{0,3}|"
    r"PREFACE[\s,\.]+[ivxlcdmIVXLCDM]{1,6}|"
    r"[ivxlcdmIVXLCDM]{1,6}\s+PREFACE\.?|"
    r"[A-Z]{1,2}\s*\d?|"
    r"[\d\s\.,\-\[\]\(\)IVXLCDMivxlcdm]{1,12}"
    r")$",
    re.IGNORECASE,
)

INLINE_ZH_HEADER_RE = re.compile(
    r"^(?:"
    r"[〔［\[\(（][^〕］\]\)）]{0,45}(?:页眉|页码|页脚|印张|书帖|图书馆|扫描)[^〕］\]\)）]{0,45}[〕］\]\)）]\s*|"
    r"[一二三四五六七八九十百\d]+章[］\]\.]\s*[^\d\n]{1,30}\s*\d{1,3}\s*|"
    r"\d{1,3}\s*自然地理学[^\n]{0,25}[］\]]\s*"
    r")+"
)
MID_ZH_HEADER_RE = re.compile(
    r"[〔［][^〕］]{0,95}(?:"
    r"原书页眉|原书第\s*\d+\s*页|自然地理学|原书页脚|印张号|原图另含|原图注记|"
    r"图\s*\d+\s*(?:图内文字|标注)|底本分数模糊|承上段|续前页注|注\{\{FN:\d+\}\}续|注[¹²³⁴]续|"
    r"第[一二三四五六七八九十百\d]+章|^[一二三四五六七八九十]+章|\|\s*\d+|｜\s*\d+|·\s*\d+|^\d{2,3}$"
    r")[^〕］]{0,95}[〕］]"
)
PURE_NUM_BRACKET_RE = re.compile(r"[〔［]\s*(?:\d{1,3}|[一二三四五六七八九十]{1,3}章|第\s*[一二三四五六七八九十\d]+\s*章[^\〕］]{0,40})\s*[〕］]")
INLINE_FOOTNOTE_BRACKET_RE = re.compile(r"[〔［]\s*(?:原书脚注[：:]?|[\*¹²³⁴]\s*原注[：:]?|原注\s*\d*[：:]?|注[¹²³⁴][：:]?)\s*([^〕］]{3,160})[〕］]")
INLINE_EN_HEADER_RE = re.compile(
    r"^(?:"
    r"\[?(?:CHAP|CH)\.?\s*[IVXLCDM0-9l]+\.?\]?\s*[A-Z][A-Z\s\.\,\-\—\'\"\(\)]{1,50}\s+\d{1,3}\s+|"
    r"[IVXLCDM]{1,5}\.?\]\s*[A-Z][A-Z\s\.\,\-\—\'\"\(\)]{1,50}\s+\d{1,3}\s+|"
    r"\d{1,3}\s+PHYSIOGRAPHY\.?\s*(?:\[?(?:CHAP|CH)\.?\s*[IVXLCDM0-9l]*\.?\]?)?\s+"
    r")+"
)

FOOTNOTE_START_RE = re.compile(r"^[¹²³⁴⁵⁶⁷⁸⁹\*†‡§]")
FIG_NUM_ZH_RE = re.compile(r"^图\s*(\d{1,3})\s*[：:．\.\—\-]")
FIG_NUM_EN_RE = re.compile(r"^Fig\.?\s*(\d{1,3})\b", re.IGNORECASE)
ZH_TERMINAL_CHARS = tuple("。！？：；……”』）】》.!?\"'")
KEEP_SHORT_EN = {"PREFACE TO THE THIRD EDITION.", "T. H. H.", "London,", "November, 1877.", "London, June, 1880."}


def clean_inline_headers(p: dict) -> dict:
    p = dict(p)
    zh = INLINE_ZH_HEADER_RE.sub("", p["zh"]).strip()
    zh = MID_ZH_HEADER_RE.sub("", zh)
    zh = PURE_NUM_BRACKET_RE.sub("", zh)
    # Restore Trafalgar Square well depth obscured by 1892 library stamp (verified from 1883 Macmillan ed.)
    if "特拉法加广场" in zh and "图书馆印章遮盖" in zh:
        zh = re.sub(r"深达地表〔原书此处受图书馆印章遮盖〕[^。；]*", "深达地表以下约 390 英尺（约 119 米）", zh)
        zh = zh.replace("〔原书此处受图书馆印章遮盖〕", "")
    zh = zh.replace("〔Seismology〕", "（Seismology）").replace("〔seismos〕", "（seismos）")
    zh = re.sub(r"[〔［]图\s*\d+[：:][^〕］]{2,60}[〕］]", "", zh)
    zh = re.sub(r"[〔［]原书脚注[〕］]", "", zh)
    zh = re.sub(r"[〔［]原表末行[^〕］]{2,60}[〕］]", "", zh)
    zh = re.sub(r"\s{2,}", " ", zh)
    p["zh"] = zh.strip()
    en = INLINE_EN_HEADER_RE.sub("", p["en"]).strip()
    en = re.sub(r"\s*\b\d{1,3}\s+PHYSIOGRAPHY\.?\s*(?:\[?(?:CHAP|CH)\.?\s*[IVXLCDM0-9l]*\.?\]?)?\s*", " ", en, flags=re.IGNORECASE)
    en = re.sub(r"\s*\[(?:CHAP|CH)\.?\s*[IVXLCDM0-9l]*\.?\]?\s*", " ", en, flags=re.IGNORECASE)
    p["en"] = re.sub(r"\s{2,}", " ", en).strip()
    return p


def is_scan_artifact(p: dict) -> bool:
    en = p.get("en", "").strip()
    zh = p.get("zh", "").strip()
    if not en and not zh:
        return True
    if en in KEEP_SHORT_EN or "THIRD EDITION" in en.upper():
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
    return bool(FOOTNOTE_START_RE.match(zh) or FOOTNOTE_START_RE.match(en))


def is_caption_para(p: dict) -> int:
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
    zh = p["zh"].strip()
    en = p["en"].strip()
    if is_caption_para(p) or is_footnote(p):
        return False
    if en in KEEP_SHORT_EN or "THIRD EDITION" in en.upper() or zh in ("第三版序言", "伦敦，", "T·H·H"):
        return False
    if len(zh) <= 18 and not zh.endswith(ZH_TERMINAL_CHARS) and len(en.split()) <= 5:
        # Don't drop real unfinished Chinese sentence openers like "倘若有人乘坐气球在高空飞越任何"
        if re.search(r"(倘若|随着|由于|因为|如果|当|然而|因此|但是|但是|在|从|这|那|他|她|我们|人们)", zh[:4]):
            return False
        return True
    return False


def clean_and_dedup_notes(raw_notes: list) -> list:
    """Clean internal chunk IDs from note titles and consolidate duplicate imperial-unit notes."""
    out = []
    seen_terms = set()
    has_imperial_note = False
    for n in raw_notes:
        term = re.sub(r"[（\(]\s*c\d+-p\d+[^）\)]*[）\)]", "", str(n.get("term", ""))).strip()
        note = str(n.get("note", "")).strip()
        if not term or not note:
            continue
        is_imp = ("英制单位" in term or "度量衡" in term) and "云量" not in term
        if is_imp:
            if has_imperial_note:
                continue
            has_imperial_note = True
            term = "英制单位换算"
        if term in seen_terms:
            continue
        seen_terms.add(term)
        out.append({"term": term, "note": note})
    return out


def bind_note_anchors(paragraphs: list, notes: list) -> list:
    """For every note, find the exact best body paragraph ID and matched Chinese phrase for in-text [注N] anchor."""
    prose = [p for p in paragraphs if p.get("kind") != "caption"]
    if not prose:
        return notes

    bound = []
    for idx, n in enumerate(notes, 1):
        term = n["term"]
        note_txt = n["note"]
        # Candidate search keys from term (strip "现代视角：" prefix & parentheticals)
        clean_term = re.sub(r"^现代视角[：:]\s*", "", term).strip()
        parts = [s.strip() for s in re.split(r"[（\(）\)、：:/与及和“”\"《》\s]+", clean_term) if len(s.strip()) >= 2]
        # Prefer exact clean_term first, then individual parts
        candidates = ([clean_term] if len(clean_term) >= 2 else []) + parts
        # Special fallback keywords for unit conversion notes
        if "英制单位" in term or "度量衡" in term:
            candidates.extend(["英里", "英尺", "英寸", "加仑", "英亩", "浔", "°F"])

        best_pid = None
        best_match = ""
        # 1. Exact candidate match in prose
        for cand in candidates:
            for p in prose:
                if cand in p["zh"]:
                    best_pid = p["id"]
                    best_match = cand
                    break
            if best_pid:
                break

        # 2. Overlap scoring between 2-char Chinese n-grams of (term + note) and each prose paragraph
        if not best_pid:
            zh_tokens = set(re.findall(r"[\u4e00-\u9fff]{2}", clean_term + " " + note_txt[:80]))
            zh_tokens -= {"现代", "视角", "实际", "通常", "约合", "单位", "换算", "由于", "因此", "认为", "主要", "形成", "如今", "今天", "其实", "并非"}
            best_score = -1
            for p in prose:
                score = sum(1 for tok in zh_tokens if tok in p["zh"])
                if score > best_score:
                    best_score = score
                    best_pid = p["id"]
                    # Find one matching 2-4 char token for anchor placement
                    best_match = next((tok for tok in zh_tokens if tok in p["zh"]), "")

        item = dict(n)
        pid = best_pid or prose[0]["id"]
        item["anchor_pid"] = pid
        item["anchor_match"] = best_match
        p_idx = next((i for i, p in enumerate(paragraphs) if p["id"] == pid), 0)
        c_pos = paragraphs[p_idx]["zh"].find(best_match) if best_match else len(paragraphs[p_idx]["zh"])
        if c_pos < 0:
            c_pos = len(paragraphs[p_idx]["zh"])
        item["_sort_key"] = (p_idx, c_pos)
        bound.append(item)

    # Sort strictly by reading order in chapter, then number 1..N
    bound.sort(key=lambda x: x["_sort_key"])
    for idx, item in enumerate(bound, 1):
        item.pop("_sort_key", None)
        item["num"] = idx
    return bound


def assemble_chapter(ch_meta: dict, fig_manifest: dict):
    num = ch_meta["number"]
    en_title = ch_meta["en_title"]
    zh_title = ch_meta["zh_title"]
    chunk_files = sorted(ZH_CHUNKS_DIR.glob(f"c{num:02d}_chunk*.json"))
    if not chunk_files:
        raise FileNotFoundError(f"No translated chunks found for Ch {num:02d}")

    raw_paras = []
    raw_notes = []
    for cf in chunk_files:
        c = json.loads(cf.read_text(encoding="utf-8"))
        for p in c["paragraphs"]:
            if is_scan_artifact(p):
                continue
            p = clean_inline_headers(p)
            if not p["zh"]:
                continue
            raw_paras.append(p)
        raw_notes.extend(c.get("notes", []))

    # Pass 1: Separate author footnotes (binding each to its preceding paragraph) and tag figures
    body = []
    footnotes = []
    seen_figs = set()
    fn_symbol_re = re.compile(r"([¹²³⁴⁵⁶⁷⁸⁹†‡]|\*(?=[（\(，。；、\s]|$))")
    for p in raw_paras:
        if is_footnote(p):
            fn_num = len(footnotes) + 1
            clean_fn_zh = re.sub(r"^[¹²³⁴⁵⁶⁷⁸⁹\*†‡§\s]+", "", p["zh"]).strip()
            clean_fn_en = re.sub(r"^[¹²³⁴⁵⁶⁷⁸⁹\*†‡§\s]+", "", p["en"]).strip()
            # Look backward up to 6 items in body for an unclaimed footnote symbol
            bound_pid = body[-1]["id"] if body else ""
            matched_sym = False
            for back in reversed(body[-6:]):
                if fn_symbol_re.search(back["zh"]):
                    back["zh"] = fn_symbol_re.sub(f"{{{{FN:{fn_num}}}}}", back["zh"], count=1)
                    bound_pid = back["id"]
                    matched_sym = True
                    break
            if not matched_sym and body:
                body[-1]["zh"] = body[-1]["zh"] + f"{{{{FN:{fn_num}}}}}"
            footnotes.append({
                "num": fn_num,
                "id": p["id"],
                "anchor_pid": bound_pid,
                "en": clean_fn_en,
                "zh": clean_fn_zh,
            })
            continue
        # Extract any inline bracketed footnote 〔* 原注：...〕 into footnotes list
        def _hoist_inline_fn(m):
            fn_num = len(footnotes) + 1
            footnotes.append({
                "num": fn_num,
                "id": f"{p['id']}-ifn{fn_num}",
                "anchor_pid": p["id"],
                "en": "",
                "zh": m.group(1).strip(),
            })
            return f"{{{{FN:{fn_num}}}}}"
        if INLINE_FOOTNOTE_BRACKET_RE.search(p["zh"]):
            p["zh"] = INLINE_FOOTNOTE_BRACKET_RE.sub(_hoist_inline_fn, p["zh"])
        fnum = is_caption_para(p)
        if fnum:
            if fnum in seen_figs:
                continue
            seen_figs.add(fnum)
            p["kind"] = "caption"
            p["fig_num"] = fnum
            finfo = fig_manifest.get(str(fnum))
            if finfo and (ROOT / "docs" / finfo["file"]).exists():
                p["fig"] = finfo["file"]
        body.append(p)

    # Pass 2: Drop orphan diagram labels near figure captions (or pure table-header fragments)
    cleaned = []
    n_body = len(body)
    for i, p in enumerate(body):
        if is_orphan_diagram_label(p):
            near_fig = any(body[j].get("kind") == "caption" for j in range(max(0, i - 1), min(n_body, i + 6)))
            if near_fig:
                continue
        cleaned.append(p)

    # Pass 3: Merge paragraphs split mid-sentence across 1892 page breaks / inline figures
    merged = []
    i = 0
    while i < len(cleaned):
        cur = dict(cleaned[i])
        is_keep_short = cur["en"].strip() in KEEP_SHORT_EN or cur["zh"].strip() in ("第三版序言", "伦敦，", "T·H·H", "1877 年 11 月", "伦敦，1880 年 6 月")
        if cur.get("kind") != "caption" and not is_keep_short and not cur["zh"].endswith(ZH_TERMINAL_CHARS):
            deferred_caps = []
            j = i + 1
            while j < len(cleaned):
                if cleaned[j].get("kind") == "caption":
                    deferred_caps.append(cleaned[j])
                    j += 1
                    continue
                nxt = cleaned[j]
                # Don't merge into a signature/heading or table row
                if nxt["en"].strip() in KEEP_SHORT_EN or "……" in nxt["zh"][:15]:
                    break
                cur["zh"] = cur["zh"] + nxt["zh"]
                cur["en"] = (cur["en"] + " " + nxt["en"]).strip()
                j += 1
                if cur["zh"].endswith(ZH_TERMINAL_CHARS):
                    break
            merged.append(cur)
            merged.extend(deferred_caps)
            i = j
            continue
        merged.append(cur)
        i += 1

    paragraphs = merged
    # Refresh footnote anchor_pid after Pass 3 paragraph merges
    for f in footnotes:
        token = f"{{{{FN:{f['num']}}}}}"
        for p in paragraphs:
            if token in p["zh"]:
                f["anchor_pid"] = p["id"]
                break

    # Clean {{FN:N}} tokens for plain-text Markdown/EPUB while keeping [原N] in Markdown
    notes = bind_note_anchors(paragraphs, clean_and_dedup_notes(raw_notes))
    zh_chars = sum(len(re.sub(r"\{\{FN:\d+\}\}", "", p["zh"])) for p in paragraphs)

    # Write docs/data/chapter-XX.json (keeps {{FN:N}} for exact clickable badge placement in app.js)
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
        zh_md = re.sub(r"\{\{FN:(\d+)\}\}", r"[原\1]", p["zh"])
        if p.get("kind") == "caption":
            if p.get("fig"):
                zh_lines.append(f"![{zh_md}](../docs/{p['fig']})\n")
                bi_lines.append(f"![{zh_md}](../docs/{p['fig']})\n")
            zh_lines.append(f"> {zh_md}\n")
            bi_lines.append(f"> {p['en']}\n>\n> {zh_md}\n")
        else:
            zh_lines.append(zh_md + "\n")
            bi_lines.append(f"{p['en']}\n\n{zh_md}\n")

    if footnotes:
        zh_lines.append("\n## 原著脚注\n")
        bi_lines.append("\n## 原著脚注\n")
        for fn_item in footnotes:
            zh_lines.append(f"- **[原{fn_item['num']}]** {fn_item['zh']}")
            bi_lines.append(f"- **[原{fn_item['num']}]** {fn_item['zh']}  \n  *{fn_item['en']}*")

    if notes:
        zh_lines.append("\n## 历史地名与现代视角译注\n")
        bi_lines.append("\n## 历史地名与现代视角译注\n")
        for n in notes:
            line = f"{n['num']}. **{n['term']}**：{n['note']}"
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
