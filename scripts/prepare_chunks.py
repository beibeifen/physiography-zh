#!/usr/bin/env python3
"""Slice all 22 sections (Preface + Ch 01..21) into balanced translation chunks (~1,600-2,000 EN words each)."""
import json
from pathlib import Path

EN_DIR = Path(r"e:\Projects\github_star\physiography-zh\corpus\en")
CHUNK_DIR = Path(r"e:\Projects\github_star\physiography-zh\corpus\chunks")
TARGET_WORDS = 1750


def main():
    CHUNK_DIR.mkdir(parents=True, exist_ok=True)
    # Clean old chunks
    for old in CHUNK_DIR.glob("*.json"):
        old.unlink()

    chunk_index = []
    for fn in sorted(EN_DIR.glob("chapter-*.json")):
        ch = json.loads(fn.read_text(encoding="utf-8"))
        num = ch["number"]
        paras = ch["paragraphs"]
        chunks = []
        cur = []
        cur_words = 0
        for p in paras:
            w = len(p["en"].split())
            if cur and cur_words + w > TARGET_WORDS and cur_words >= 800:
                chunks.append(cur)
                cur = []
                cur_words = 0
            cur.append(p)
            cur_words += w
        if cur:
            # Merge tiny trailing chunk (<350 words) into previous if possible
            if chunks and cur_words < 350:
                chunks[-1].extend(cur)
            else:
                chunks.append(cur)

        for idx, c_paras in enumerate(chunks, 1):
            cid = f"c{num:02d}_chunk{idx:02d}"
            c_words = sum(len(p["en"].split()) for p in c_paras)
            out_path = CHUNK_DIR / f"{cid}.json"
            out_path.write_text(
                json.dumps(
                    {
                        "chunk_id": cid,
                        "chapter_number": num,
                        "en_title": ch["en_title"],
                        "zh_title": ch["zh_title"],
                        "chunk_index": idx,
                        "total_chunks_in_chapter": len(chunks),
                        "word_count": c_words,
                        "paragraphs": c_paras,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            chunk_index.append({"chunk_id": cid, "chapter": num, "paras": len(c_paras), "words": c_words})

    (CHUNK_DIR / "_index.json").write_text(json.dumps(chunk_index, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Prepared {len(chunk_index)} balanced chunks across 22 sections.")


if __name__ == "__main__":
    main()
