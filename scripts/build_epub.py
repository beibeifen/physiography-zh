#!/usr/bin/env python3
"""Build dual-licensed EPUB 3.0 editions (Chinese-only & Bilingual) with 5 embedded 1892 Coloured Plates."""
import html
import json
import re
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(r"e:\Projects\github_star\physiography-zh")
DOCS_DATA = ROOT / "docs" / "data"
PLATES_DIR = ROOT / "docs" / "images" / "plates"
FIGS_DIR = ROOT / "docs" / "images" / "figures"
OUT_DIR = ROOT / "docs" / "downloads"
OUT_DIR.mkdir(parents=True, exist_ok=True)

PLATES = [
    ("plate-01", 1, "plate-01-thames-contoured.jpg", "图版 I · 泰晤士河盆地等高线地形图（1892）"),
    ("plate-02", 1, "plate-02-britain-river-basins.jpg", "图版 II · 大不列颠与爱尔兰河流流域划分图（1892）"),
    ("plate-03", 3, "plate-03-clouds.jpg", "图版 III · 典型云状彩色图谱（1892）"),
    ("plate-04", 3, "plate-04-england-rainfall.jpg", "图版 IV · 英格兰与威尔士年降水量分布图（1892）"),
    ("plate-05", 17, "plate-05-thames-geology.jpg", "图版 V · 泰晤士河盆地地质构造图与剖面图（1892）"),
]

EPUB_CSS = """body { font-family: "Noto Serif SC", "Songti SC", Georgia, serif; line-height: 1.8; color: #222; margin: 1em 1.2em; }
h1, h2 { color: #1d4d4f; font-weight: 700; }
h1 { font-size: 1.5em; text-align: center; margin-bottom: 0.25em; }
.en-sub { text-align: center; font-style: italic; color: #666; margin: 0 0 1.6em; font-size: 0.95em; }
p { text-indent: 2em; margin: 0 0 0.85em; text-align: justify; }
p.en { text-indent: 0; font-family: Georgia, serif; font-size: 0.92em; color: #444; margin: 0.4em 0 0.35em; }
p.zh-bi { text-indent: 0; margin: 0 0 1.05em; padding-bottom: 0.7em; border-bottom: 1px dotted #ccc; }
p.caption { text-indent: 0; font-size: 0.88em; color: #555; border-left: 3px solid #8c6a32; padding-left: 0.8em; margin: 1em 0; }
figure { margin: 1.2em 0 1.6em; text-align: center; page-break-inside: avoid; }
figure img { max-width: 100%; height: auto; border: 1px solid #ccc; }
figcaption { font-size: 0.84em; color: #555; margin-top: 0.4em; }
.notes { margin-top: 2em; padding: 0.9em 1.1em; background: #f6f2e9; border-top: 2px solid #1d4d4f; font-size: 0.88em; }
.notes h3 { margin: 0 0 0.6em; font-size: 1em; color: #1d4d4f; }
.notes ol { margin: 0; padding-left: 1.4em; }
.notes li { margin-bottom: 0.45em; }
.colophon { margin-top: 2em; font-size: 0.88em; color: #444; line-height: 1.7; }
"""


def xhtml_doc(title: str, body: str) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<!DOCTYPE html>\n'
        '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="zh-CN">\n'
        f'<head><meta charset="utf-8"/><title>{html.escape(title)}</title>'
        '<link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
        f'<body>{body}</body></html>\n'
    )


def build_epub(bilingual: bool):
    suffix = "bilingual" if bilingual else "zh"
    out_path = OUT_DIR / f"physiography-{suffix}.epub"
    book_title = "自然地理学：自然研究导论（中英对照版）" if bilingual else "自然地理学：自然研究导论"
    uid = f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, f'https://github.com/beibeifen/physiography-zh/{suffix}')}"
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    rights_text = (
        "English source text & 1892 plates: Thomas Henry Huxley, Physiography (1877/1892), Public Domain. "
        "Chinese translation & modern earth-science notes: CC BY-SA 4.0 (beibeifen/physiography-zh)."
    )

    chapters = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(DOCS_DATA.glob("chapter-*.json"))]

    with zipfile.ZipFile(out_path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        zf.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
            '  <rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>\n'
            '</container>\n',
            compress_type=zipfile.ZIP_DEFLATED,
        )
        zf.writestr("OEBPS/style.css", EPUB_CSS, compress_type=zipfile.ZIP_DEFLATED)

        manifest_items = [
            '<item id="css" href="style.css" media-type="text/css"/>',
            '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
            '<item id="titlepage" href="titlepage.xhtml" media-type="application/xhtml+xml"/>',
        ]
        spine_items = ['<itemref idref="titlepage"/>']
        nav_links = []

        # Embed 5 original 1892 coloured plates
        for pid, _, fname, _ in PLATES:
            img_path = PLATES_DIR / fname
            if img_path.exists():
                zf.writestr(f"OEBPS/images/{fname}", img_path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
                manifest_items.append(f'<item id="{pid}" href="images/{fname}" media-type="image/jpeg"/>')

        # Embed extracted woodcut figures
        added_figs = set()
        for ch in chapters:
            for p in ch["paragraphs"]:
                frel = p.get("fig")
                if frel and frel not in added_figs:
                    fpath = ROOT / "docs" / frel
                    if fpath.exists():
                        added_figs.add(frel)
                        fid = fpath.stem.replace("-", "_")
                        zf.writestr(f"OEBPS/images/{fpath.name}", fpath.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
                        manifest_items.append(f'<item id="{fid}" href="images/{fpath.name}" media-type="image/jpeg"/>')

        title_body = f"""
        <h1>{html.escape(book_title)}</h1>
        <p class="en-sub">Physiography: An Introduction to the Study of Nature (1877 / 1892)</p>
        <div class="colophon">
          <p style="text-indent:0"><strong>作者</strong>：T·H·赫胥黎（Thomas Henry Huxley, F.R.S.）</p>
          <p style="text-indent:0"><strong>底本</strong>：1892 年授权版（Public Domain，附 5 幅 Stanford 地理出版社原版彩色图版）</p>
          <p style="text-indent:0"><strong>中文译文与现代视角译注</strong>：开源社区精译本，采用 <strong>CC BY-SA 4.0</strong> 协议发布</p>
          <p style="text-indent:0"><strong>项目主页</strong>：https://github.com/beibeifen/physiography-zh</p>
        </div>
        """
        zf.writestr("OEBPS/titlepage.xhtml", xhtml_doc(book_title, title_body), compress_type=zipfile.ZIP_DEFLATED)

        for ch in chapters:
            num = ch["number"]
            cid = f"ch{num:02d}"
            fname = f"{cid}.xhtml"
            ch_label = "序言" if num == 0 else f"第 {num} 章 · {ch['zh_title']}"
            parts = [
                f"<h1>{html.escape(ch_label)}</h1>",
                f'<div class="en-sub">{html.escape(ch["en_title"])}</div>',
            ]
            for _, pch, pfile, ptitle in PLATES:
                if pch == num and (PLATES_DIR / pfile).exists():
                    parts.append(
                        f'<figure><img src="images/{pfile}" alt="{html.escape(ptitle)}"/>'
                        f'<figcaption>{html.escape(ptitle)}</figcaption></figure>'
                    )
            for p in ch["paragraphs"]:
                is_cap = p.get("kind") == "caption"
                zh_epub = re.sub(r"\{\{FN:(\d+)\}\}", r"[原\1]", p["zh"])
                if is_cap and p.get("fig"):
                    fname_fig = Path(p["fig"]).name
                    cap_txt = f"{html.escape(zh_epub)}<br/><em>{html.escape(p['en'])}</em>" if bilingual else html.escape(zh_epub)
                    parts.append(
                        f'<figure><img src="images/{fname_fig}" alt="{html.escape(zh_epub)}"/>'
                        f'<figcaption>{cap_txt}</figcaption></figure>'
                    )
                    continue
                if bilingual:
                    cls = "caption" if is_cap else "en"
                    parts.append(f'<p class="{cls}">{html.escape(p["en"])}</p>')
                    parts.append(f'<p class="{"caption" if is_cap else "zh-bi"}">{html.escape(zh_epub)}</p>')
                else:
                    cls = ' class="caption"' if is_cap else ""
                    parts.append(f'<p{cls}>{html.escape(zh_epub)}</p>')
            if ch.get("footnotes"):
                fn_li = "".join(
                    f"<li><strong>[原{f.get('num', idx)}]</strong> {html.escape(f['zh'])}"
                    + (f"<br/><em>[{f.get('num', idx)}] {html.escape(f['en'])}</em>" if bilingual else "")
                    + "</li>"
                    for idx, f in enumerate(ch["footnotes"], 1)
                )
                parts.append(f'<div class="notes"><h3>原著脚注</h3><ul style="list-style:none;padding-left:0">{fn_li}</ul></div>')
            if ch.get("notes"):
                note_li = "".join(
                    f"<li><strong>{html.escape(n['term'])}</strong>：{html.escape(n['note'])}</li>"
                    for n in ch["notes"]
                )
                parts.append(f'<div class="notes"><h3>历史地名与现代视角译注</h3><ol>{note_li}</ol></div>')

            zf.writestr(f"OEBPS/{fname}", xhtml_doc(ch_label, "\n".join(parts)), compress_type=zipfile.ZIP_DEFLATED)
            manifest_items.append(f'<item id="{cid}" href="{fname}" media-type="application/xhtml+xml"/>')
            spine_items.append(f'<itemref idref="{cid}"/>')
            nav_links.append(f'<li><a href="{fname}">{html.escape(ch_label)}</a></li>')

        nav_body = f'<h1>目录</h1><nav epub:type="toc"><ol>{"".join(nav_links)}</ol></nav>'
        zf.writestr("OEBPS/nav.xhtml", xhtml_doc("目录", nav_body), compress_type=zipfile.ZIP_DEFLATED)

        opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="bookid">{uid}</dc:identifier>
    <dc:title>{html.escape(book_title)}</dc:title>
    <dc:creator>Thomas Henry Huxley</dc:creator>
    <dc:language>zh-CN</dc:language>
    <dc:rights>{html.escape(rights_text)}</dc:rights>
    <meta property="dcterms:modified">{now_iso}</meta>
  </metadata>
  <manifest>
    {"".join(manifest_items)}
  </manifest>
  <spine>
    {"".join(spine_items)}
  </spine>
</package>
"""
        zf.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)

    print(f"[EPUB OK] {out_path.name} ({out_path.stat().st_size:,} bytes, {len(chapters)} sections)")


if __name__ == "__main__":
    build_epub(bilingual=False)
    build_epub(bilingual=True)
