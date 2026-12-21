#!/usr/bin/env python3
"""Extract all 122 original Victorian woodcut figures from Huxley's 1892 Physiography PDF."""
import io
import json
import re
from pathlib import Path

import pymupdf
from PIL import Image, ImageChops

PDF_PATH = Path(r"C:\Users\yuanrun\.gemini\antigravity\brain\fcb26823-d176-4e0e-bf89-33c8e8bfb24d\scratch\huxley_physiography_1892.pdf")
TXT_PATH = Path(r"C:\Users\yuanrun\.gemini\antigravity\brain\fcb26823-d176-4e0e-bf89-33c8e8bfb24d\scratch\huxley_physiography_1892.txt")
OUT_DIR = Path(r"e:\Projects\github_star\physiography-zh\docs\images\figures")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def build_page_map(doc):
    """Build monotonic mapping from printed book page (1..378) -> 0-based PDF page index."""
    anchors = {}
    for pno in range(30, 420):
        page = doc[pno]
        # Running header is always in the top 75pt
        top_blocks = [b for b in page.get_text("blocks") if b[1] < 78]
        header = " ".join(" ".join(b[4].split()) for b in top_blocks)
        # Look for isolated 1-3 digit page number in header
        nums = [int(x) for x in re.findall(r"\b(\d{1,3})\b", header)]
        for n in nums:
            # Printed page ~ pno - 30..42
            if 1 <= n <= 380 and (pno - 48) <= n <= (pno - 25):
                anchors[n] = pno
                break
    # Linearly interpolate all printed pages 1..380
    sorted_keys = sorted(anchors.keys())
    full = {}
    for bp in range(1, 381):
        if bp in anchors:
            full[bp] = anchors[bp]
        else:
            # Find nearest lower anchor
            lows = [k for k in sorted_keys if k < bp]
            if lows:
                k = lows[-1]
                full[bp] = anchors[k] + (bp - k)
            else:
                k = sorted_keys[0]
                full[bp] = max(30, anchors[k] - (k - bp))
    return full


def parse_fig_list():
    """Parse LIST OF ILLUSTRATIONS from 1892 txt to get (fig_num, caption_hint, book_page)."""
    txt = TXT_PATH.read_text(encoding="utf-8", errors="replace")
    start = txt.find("LIST  OF  ILLUSTRATIONS")
    end = txt.find("COLOURED  PLATES", start)
    block = txt[start:end]
    # Join lines into entries starting with number + dot
    lines = [re.sub(r"\s+", " ", l).strip() for l in block.splitlines() if l.strip()]
    entries = []
    cur = ""
    for l in lines:
        if re.match(r"^(?:LIST|FIG\.|PAGE|[xvi]+\s+LIST)", l, re.I):
            continue
        if re.match(r"^\d{1,3}[\.\s]", l):
            if cur:
                entries.append(cur)
            cur = l
        else:
            cur = (cur + " " + l).strip()
    if cur:
        entries.append(cur)

    figs = {}
    last_f = 0
    for e in entries:
        m = re.match(r"^(\d{1,3})[\.\s]+(.+?)\s+(\d{1,3})$", e)
        if not m:
            m2 = re.match(r"^(\d{1,3})[\.\s]+(.+)$", e)
            if m2:
                fnum = int(m2.group(1))
                rest = m2.group(2)
                tail = rest.split()[-1] if rest.split() else ""
                tail_fix = tail.replace("l", "1").replace("I", "1").replace("O", "0").replace("o", "0").replace("S", "5")
                bp = int(re.sub(r"\D", "", tail_fix)) if re.sub(r"\D", "", tail_fix) else 0
                if 1 <= fnum <= 122 and fnum > last_f and fnum not in figs:
                    figs[fnum] = (rest, bp)
                    last_f = fnum
            continue
        fnum = int(m.group(1))
        cap = re.sub(r"[\.\s]+$", "", m.group(2)).strip()
        bp = int(m.group(3))
        if 1 <= fnum <= 122 and fnum > last_f and fnum not in figs:
            figs[fnum] = (cap, bp)
            last_f = fnum

    # Enforce monotonic increasing book pages (fix mangled OCR page numbers like '^2' -> 52, '3^5' -> 315)
    for f in range(1, 123):
        if f not in figs:
            figs[f] = ("", 0)
        cap, bp = figs[f]
        prev_bp = max([figs[k][1] for k in range(1, f) if k in figs and 1 <= figs[k][1] <= 375] or [1])
        next_bps = [figs[k][1] for k in range(f + 1, 123) if k in figs and prev_bp <= figs[k][1] <= 375]
        next_bp = next_bps[0] if next_bps else 375
        if bp < prev_bp or bp > next_bp + 5:
            figs[f] = (cap, (prev_bp + next_bp) // 2)
    return figs


def trim_whitespace(im: Image.Image, pad: int = 12) -> Image.Image:
    gray = im.convert("L")
    # Threshold light beige/white background (>218 -> white)
    bw = gray.point(lambda x: 255 if x > 215 else 0)
    inv = ImageChops.invert(bw)
    bbox = inv.getbbox()
    if not bbox:
        return im
    x0 = max(0, bbox[0] - pad)
    y0 = max(0, bbox[1] - pad)
    x1 = min(im.width, bbox[2] + pad)
    y1 = min(im.height, bbox[3] + pad)
    return im.crop((x0, y0, x1, y1))


def find_caption_block(page, fnum: int, cap_hint: str):
    """Locate the caption text block for Fig. fnum on a PDF page."""
    blocks = sorted(page.get_text("blocks"), key=lambda b: b[1])
    # First pass: exact Fig. N match (not mid-paragraph prose)
    pat = re.compile(rf"^(?:Fi[g9]\.?\s*{fnum}\b|Fig\.?\s*{fnum}\s*[\.\-\—])", re.I)
    for b in blocks:
        txt = " ".join(b[4].split())
        if pat.match(txt) and len(txt) < 160:
            return b
    # Second pass: contains Fig. N near start or matches key words of caption hint
    pat2 = re.compile(rf"\bFi[g9]\.?\s*{fnum}\b", re.I)
    for b in blocks:
        txt = " ".join(b[4].split())
        if pat2.search(txt[:25]) and len(txt) < 160 and b[1] > 90:
            return b
    # Third pass: match distinctive words from cap_hint
    hint_words = [w.lower() for w in re.findall(r"[A-Za-z]{4,}", cap_hint) if w.lower() not in {"with", "from", "that", "this", "showing", "section", "across"}]
    if hint_words:
        for b in blocks:
            txt = " ".join(b[4].split())
            if len(txt) < 150 and b[1] > 90:
                hits = sum(1 for w in hint_words[:4] if w in txt.lower())
                if hits >= min(2, len(hint_words)):
                    return b
    return None


def crop_figure_above(page, cap_block, scale: float = 2.4):
    """Crop the woodcut illustration region directly above cap_block."""
    pw, ph = page.rect.width, page.rect.height
    cap_y0 = cap_block[1]
    blocks = sorted(page.get_text("blocks"), key=lambda b: b[1])

    # Identify prose paragraphs above cap_y0 (wide blocks with >= 6 words, not small diagram labels)
    y_top = 66.0  # below running header
    for b in blocks:
        if b[3] <= cap_y0 - 20 and b[1] >= 55:
            txt = " ".join(b[4].split())
            words = txt.split()
            width_ratio = (b[2] - b[0]) / pw
            # A real prose block is wide (>52% of page) and has >= 6 words (not diagram labels like "North Pole")
            if width_ratio > 0.52 and len(words) >= 6:
                y_top = max(y_top, b[3] + 3)

    # Ensure reasonable vertical span (at least 45pt)
    if cap_y0 - y_top < 45:
        y_top = max(62.0, cap_y0 - 180.0)

    rect = pymupdf.Rect(24, y_top, pw - 24, cap_y0 - 2)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=rect)
    im = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    im = trim_whitespace(im, pad=14)
    return im


def main():
    doc = pymupdf.open(PDF_PATH)
    page_map = build_page_map(doc)
    figs = parse_fig_list()

    extracted = {}
    failed = []
    for fnum in range(1, 123):
        fname = f"fig-{fnum:03d}.jpg"
        out_f = OUT_DIR / fname
        cap_hint, bp = figs[fnum]
        est_pno = page_map.get(bp, bp + 33)
        found = None
        for delta in [0, -1, 1, -2, 2, -3, 3, 4, -4, 5, -5, 6, -6]:
            pno = est_pno + delta
            if 30 <= pno < 420:
                blk = find_caption_block(doc[pno], fnum, cap_hint)
                if blk is not None:
                    found = (pno, blk)
                    break
        if not found:
            failed.append((fnum, bp, cap_hint[:40]))
            continue
        pno, blk = found
        im = crop_figure_above(doc[pno], blk)
        if im.width < 60 or im.height < 40:
            failed.append((fnum, bp, f"tiny {im.size}"))
            continue
        fname = f"fig-{fnum:03d}.jpg"
        im.save(OUT_DIR / fname, quality=88, optimize=True)
        extracted[fnum] = {"file": f"images/figures/{fname}", "pdf_page": pno + 1, "size": list(im.size)}

    (OUT_DIR / "_manifest.json").write_text(json.dumps(extracted, indent=2), encoding="utf-8")
    print(f"Extracted {len(extracted)} / 122 figures! Failed: {len(failed)}")
    if failed:
        print("Failed list:", failed[:25])


if __name__ == "__main__":
    main()
