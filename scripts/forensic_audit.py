#!/usr/bin/env python3
"""Forensic full-book audit for physiography-zh."""
import json
import re
import sys
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "docs" / "data"
FIG_DIR = Path(__file__).resolve().parent.parent / "docs" / "images" / "figures"
TERMINAL = tuple("。！？：；……”』）】》.!?\"'—")


def main():
    fig_manifest = json.loads((FIG_DIR / "_manifest.json").read_text(encoding="utf-8"))
    missing_fig_captions = []
    unclosed_paras = []
    leftover_meta = []
    short_orphan_paras = []
    unmatched_notes = []
    total_notes = 0
    attached_figs = set()
    dup_figs = []

    for fn in sorted(DATA_DIR.glob("chapter-*.json")):
        d = json.loads(fn.read_text(encoding="utf-8"))
        ch = d["number"]
        full_zh = "\n".join(p["zh"] for p in d["paragraphs"])
        for n in d.get("notes", []):
            total_notes += 1
            key = re.split(r"[（\(、：:/与及和]", n["term"])[0].strip()
            if not key or key not in full_zh:
                unmatched_notes.append((ch, n["term"]))

        for p in d["paragraphs"]:
            zh = p["zh"].strip()
            en = p["en"].strip()
            if p.get("fig_num"):
                if p["fig_num"] in attached_figs:
                    dup_figs.append((p["id"], p["fig_num"]))
                attached_figs.add(p["fig_num"])
            if p.get("kind") == "caption" and not p.get("fig"):
                missing_fig_captions.append((p["id"], zh[:55]))
            if p.get("kind") != "caption":
                if len(zh) <= 18 and not zh.endswith(TERMINAL):
                    short_orphan_paras.append((p["id"], en[:35], zh))
                elif len(zh) > 18 and not zh.endswith(TERMINAL):
                    unclosed_paras.append((p["id"], zh[-35:]))
                if re.search(r"(原书第|页眉|页码|印张|书帖|扫描|噪点|\[CHAP|\[CH\.)", zh + " " + en):
                    leftover_meta.append((p["id"], zh[:70]))

    extracted_set = {int(k) for k in fig_manifest.keys()}
    print(f"1. Figures: extracted={len(extracted_set)}/122 | attached={len(attached_figs)}/122 | dup={dup_figs}")
    print(f"   Caption paras without image ({len(missing_fig_captions)}):")
    for x in missing_fig_captions:
        print("    ", x)
    print(f"   Extracted but NOT attached ({len(extracted_set - attached_figs)}):", sorted(extracted_set - attached_figs))
    print(f"2. Short orphan non-sentence paras ({len(short_orphan_paras)}):")
    for x in short_orphan_paras[:25]:
        print("    ", x)
    print(f"3. Unclosed prose paras ({len(unclosed_paras)}):")
    for x in unclosed_paras[:20]:
        print("    ", x)
    print(f"4. Leftover meta/scan strings ({len(leftover_meta)}):")
    for x in leftover_meta[:20]:
        print("    ", x)
    print(f"5. Notes anchor matching: {total_notes - len(unmatched_notes)}/{total_notes} matched (unmatched={len(unmatched_notes)})")
    for x in unmatched_notes[:15]:
        print("     UNMATCHED NOTE:", x)


    if not attached_figs:
        print("[ERROR] No chapter data found — refusing to report a false pass.", file=sys.stderr)
        sys.exit(1)
    scan_headers = [x for x in leftover_meta if re.search(r"\[CHAP|\[CH\.|PHYSIOGRAPHY\.", x[1])]
    if dup_figs or missing_fig_captions or scan_headers:
        sys.exit(1)

if __name__ == "__main__":
    main()
