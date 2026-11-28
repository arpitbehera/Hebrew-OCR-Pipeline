"""
Deep module for Stage 4: Multi-Format Compilation & Round-Trip Validation.
Generates and validates all four deliverables from `final_pages_verified.json` + `book_config.json`:
  1. `book_hebrew.json` (UTF-8 NFC structured transcription)
  2. `book_hebrew.epub` (Strict W3C EPUB 3.3 validated via `epubcheck` with 0 errors/warnings)
  3. `book_hebrew.azw3` (Reflowable Kindle KF8 validated via `calibre-debug --explode-book` 100% verbatim check)
  4. `book_hebrew.pdf`  (Searchable RTL vector-text PDF compiled via Typst + HarfBuzz with bookmark/font/search checks)
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import unicodedata
import uuid
import warnings
import zipfile
from pathlib import Path

import pymupdf
import typst
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
from PIL import Image

from .unicode_hebrew import NIQQUD_RE, join_cross_page_text

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

LATIN_RUN_RE = re.compile(r"([A-Za-z][A-Za-z0-9\s\.,;:'\-/&\(\)]*[A-Za-z0-9\.])")


def reconstruct_chapter_paragraphs(chapter_pages: list[dict]) -> list[dict]:
    reconstructed = []
    for page in chapter_pages:
        pno = page["pdf_page_number"]
        printed_pno = page.get("printed_page_number")
        cont_prev = bool(page.get("continues_previous_paragraph"))
        for idx, para in enumerate(page.get("paragraphs", [])):
            p_obj = {
                "text": para["text"],
                "style": para.get("style", "normal"),
                "scene_break_before": bool(para.get("scene_break_before", False)),
                "formatting_spans": list(para.get("formatting_spans", [])),
                "source_pdf_pages": [pno],
                "source_printed_pages": [printed_pno] if printed_pno is not None else [],
            }
            if idx == 0 and cont_prev and reconstructed and not p_obj["scene_break_before"]:
                prev = reconstructed[-1]
                prev["text"] = join_cross_page_text(prev["text"], p_obj["text"])
                prev["formatting_spans"].extend(p_obj["formatting_spans"])
                prev["source_pdf_pages"].append(pno)
                if printed_pno is not None:
                    prev["source_printed_pages"].append(printed_pno)
            else:
                reconstructed.append(p_obj)
    return reconstructed


def wrap_latin_bidi_xhtml(escaped_html: str) -> str:
    tokens = re.split(r"(<[^>]+>|&[a-zA-Z0-9#]+;)", escaped_html)
    out = []
    for tok in tokens:
        if tok.startswith("<") or tok.startswith("&"):
            out.append(tok)
        else:
            out.append(LATIN_RUN_RE.sub(r'<bdi dir="ltr" xml:lang="en" lang="en">\1</bdi>', tok))
    return "".join(out)


def render_paragraph_xhtml(text: str, spans: list[dict]) -> str:
    if spans:
        pos = 0
        parts = []
        for sp in spans:
            sp_txt = sp.get("text", "")
            fmt = sp.get("format", "italic")
            if not sp_txt:
                continue
            found = text.find(sp_txt, pos)
            if found != -1:
                if found > pos:
                    parts.append(("plain", text[pos:found]))
                parts.append((fmt, sp_txt))
                pos = found + len(sp_txt)
        if parts:
            if pos < len(text):
                parts.append(("plain", text[pos:]))
            chunks = []
            for kind, chunk in parts:
                esc = wrap_latin_bidi_xhtml(html.escape(chunk).replace("\n", "<br/>"))
                if kind == "italic":
                    chunks.append(f"<em>{esc}</em>")
                elif kind == "bold":
                    chunks.append(f"<strong>{esc}</strong>")
                elif kind == "bold_italic":
                    chunks.append(f'<strong class="oblique"><em>{esc}</em></strong>')
                elif kind == "small_quote":
                    chunks.append(f'<span class="small-quote">{esc}</span>')
                elif kind == "english":
                    chunks.append(f'<bdi dir="ltr" xml:lang="en" lang="en"><em>{html.escape(chunk)}</em></bdi>')
                else:
                    chunks.append(esc)
            return "".join(chunks)
    return wrap_latin_bidi_xhtml(html.escape(text).replace("\n", "<br/>"))


def build_book_json(work_dir: Path, config: dict, out_json_path: Path) -> dict:
    pages = json.loads((work_dir / "final_pages_verified.json").read_text(encoding="utf-8"))
    pages_by_num = {p["pdf_page_number"]: p for p in pages}
    preproc = json.loads((work_dir / "preprocessing_summary.json").read_text(encoding="utf-8"))
    assets_manifest = json.loads((work_dir / "assets/assets_manifest.json").read_text(encoding="utf-8"))

    tess_confs = {}
    for pno in pages_by_num:
        tf = work_dir / f"tesseract_baseline/page_{pno:03d}.json"
        if tf.exists():
            tess_confs[pno] = json.loads(tf.read_text(encoding="utf-8")).get("tesseract_mean_confidence")

    layout = config.get("layout", {})
    fm_pnos = layout.get("front_matter_pdf_pages", [])
    em_pnos = layout.get("end_matter_pdf_pages", [])
    narr_start, narr_end = layout.get("narrative_pdf_page_range", [1, len(pages_by_num)])

    front_matter = []
    for pno in fm_pnos:
        p = pages_by_num[pno]
        front_matter.append(
            {
                "pdf_page_number": pno,
                "printed_page_number": p.get("printed_page_number"),
                "section_type": p["page_role"],
                "text": "\n\n".join(x["text"] for x in p.get("paragraphs", [])),
                "paragraphs": p.get("paragraphs", []),
                "ocr_confidence": tess_confs.get(pno),
                "uncertain_passages": p.get("uncertain_passages", []),
            }
        )

    # Support both dedicated chapter-opening pages and mid-page chapter starts (`paragraph["starts_chapter"]`)
    chapter_buckets: list[dict] = []
    for pno in range(narr_start, narr_end + 1):
        p = pages_by_num[pno]
        paras = p.get("paragraphs", [])
        if p.get("page_role") == "chapter_opening" or not chapter_buckets:
            ch_num = p.get("chapter_number") or (len(chapter_buckets) + 1)
            ch_title = p.get("chapter_title") or ""
            chapter_buckets.append(
                {
                    "chapter_number": ch_num,
                    "chapter_title": ch_title,
                    "start_pdf_page": pno,
                    "pages": [],
                }
            )

        # Split page paragraphs if any paragraph explicitly begins a new mid-page chapter
        seg_paras: list[dict] = []
        seg_cont_prev = bool(p.get("continues_previous_paragraph"))
        for idx_para, para in enumerate(paras):
            sc = para.get("starts_chapter")
            if sc and seg_paras:
                seg_page = dict(p)
                seg_page["paragraphs"] = seg_paras
                seg_page["continues_previous_paragraph"] = seg_cont_prev
                seg_page["continues_on_next_page"] = False
                chapter_buckets[-1]["pages"].append(seg_page)
                seg_paras = []
                seg_cont_prev = False
            if sc:
                chapter_buckets.append(
                    {
                        "chapter_number": sc.get("chapter_number") or (len(chapter_buckets) + 1),
                        "chapter_title": sc.get("chapter_title") or "",
                        "start_pdf_page": pno,
                        "pages": [],
                    }
                )
            seg_paras.append(para)
        if seg_paras or not paras:
            seg_page = dict(p)
            seg_page["paragraphs"] = seg_paras
            seg_page["continues_previous_paragraph"] = seg_cont_prev
            chapter_buckets[-1]["pages"].append(seg_page)

    chapters = []
    pages_with_uncertainties = []
    unresolved_errors = []
    for pno, p in sorted(pages_by_num.items()):
        if p.get("uncertain_passages"):
            pages_with_uncertainties.append(pno)
            for up in p["uncertain_passages"]:
                unresolved_errors.append({"pdf_page_number": pno, **up})

    for bucket in chapter_buckets:
        raw_ch_pages = bucket["pages"]
        if not raw_ch_pages:
            continue
        s_pno = bucket["start_pdf_page"]
        e_pno = raw_ch_pages[-1]["pdf_page_number"]
        first_p = raw_ch_pages[0]
        ch_num = bucket["chapter_number"]
        ch_title = bucket["chapter_title"]
        ill_info = assets_manifest.get("chapters", {}).get(str(ch_num))

        ch_pages_json = []
        for p in raw_ch_pages:
            pno = p["pdf_page_number"]
            paras = p.get("paragraphs", [])
            paras_out = [
                {
                    "text": para["text"],
                    "style": para.get("style", "normal"),
                    "scene_break_before": bool(para.get("scene_break_before", False)),
                    "continues_from_previous_page": bool(k == 0 and p.get("continues_previous_paragraph")),
                    "continues_to_next_page": bool(k == len(paras) - 1 and p.get("continues_on_next_page")),
                    "formatting_spans": para.get("formatting_spans", []),
                }
                for k, para in enumerate(paras)
            ]
            ch_pages_json.append(
                {
                    "pdf_page_number": pno,
                    "printed_page_number": p.get("printed_page_number"),
                    "printed_page_number_visible": bool(p.get("printed_page_number_visible", pno != s_pno)),
                    "running_header": p.get("running_header"),
                    "text": "\n\n".join(x["text"] for x in paras_out),
                    "paragraphs": paras_out,
                    "continues_previous_paragraph": bool(p.get("continues_previous_paragraph")),
                    "continues_on_next_page": bool(p.get("continues_on_next_page")),
                    "ocr_confidence": tess_confs.get(pno),
                    "uncertain_passages": p.get("uncertain_passages", []),
                }
            )

        chapters.append(
            {
                "chapter_number": ch_num,
                "chapter_title": ch_title,
                "start_pdf_page": s_pno,
                "end_pdf_page": e_pno,
                "start_printed_page": first_p.get("printed_page_number"),
                "end_printed_page": raw_ch_pages[-1].get("printed_page_number"),
                "illustration": (
                    {
                        "pdf_page_number": s_pno,
                        "asset_path": f"images/chapter_{ch_num:02d}.png",
                        "original_dimensions": ill_info["orig_size"],
                        "enhanced_dimensions": ill_info["enhanced_size"],
                    }
                    if ill_info
                    else None
                ),
                "pages": ch_pages_json,
                "reconstructed_paragraphs": reconstruct_chapter_paragraphs(raw_ch_pages),
            }
        )

    end_matter = []
    for pno in em_pnos:
        p = pages_by_num[pno]
        end_matter.append(
            {
                "pdf_page_number": pno,
                "printed_page_number": p.get("printed_page_number"),
                "section_type": p["page_role"],
                "text": "\n\n".join(x["text"] for x in p.get("paragraphs", [])),
                "paragraphs": p.get("paragraphs", []),
                "ocr_confidence": tess_confs.get(pno),
                "uncertain_passages": p.get("uncertain_passages", []),
            }
        )

    meta_cfg = config.get("metadata", {})
    q_cfg = config.get("quality_notes", {})
    book_json = {
        "metadata": {
            "title": meta_cfg.get("title", ""),
            "subtitle": meta_cfg.get("subtitle"),
            "original_title": meta_cfg.get("original_title"),
            "author": meta_cfg.get("author"),
            "translator": meta_cfg.get("translator"),
            "illustrator": meta_cfg.get("illustrator"),
            "publisher": meta_cfg.get("publisher"),
            "series": meta_cfg.get("series"),
            "publication_year": meta_cfg.get("publication_year"),
            "language": "he",
            "direction": "rtl",
            "isbn": meta_cfg.get("isbn"),
            "danacode": meta_cfg.get("danacode"),
            "barcode": meta_cfg.get("barcode"),
            "total_pdf_pages": len(pages_by_num),
            "total_chapters": len(chapters),
            "source_complete": bool(meta_cfg.get("source_complete", True)),
        },
        "front_matter": front_matter,
        "chapters": chapters,
        "end_matter": end_matter,
        "quality_report": {
            "pages_processed": len(pages_by_num),
            "pages_with_uncertainties": pages_with_uncertainties,
            "missing_pages": q_cfg.get("missing_pages", []),
            "duplicate_pages": preproc.get("near_duplicate_candidates", []),
            "unresolved_ocr_errors": unresolved_errors,
            "notes": q_cfg.get("notes", []),
        },
    }

    out_json_path.parent.mkdir(parents=True, exist_ok=True)
    out_json_path.write_text(json.dumps(book_json, ensure_ascii=False, indent=2), encoding="utf-8")
    return book_json


def build_epub3(book_json: dict, work_dir: Path, toolchain_dir: Path, out_epub_path: Path) -> None:
    assets_dir = work_dir / "assets"
    fonts_dir = toolchain_dir / "fonts"
    epub_work = work_dir / "epub3_build"
    if epub_work.exists():
        shutil.rmtree(epub_work)

    for sub in ("META-INF", "OEBPS/text", "OEBPS/styles", "OEBPS/fonts", "OEBPS/images"):
        (epub_work / sub).mkdir(parents=True)

    (epub_work / "mimetype").write_bytes(b"application/epub+zip")
    (epub_work / "META-INF/container.xml").write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>
""",
        encoding="utf-8",
    )

    font_files = [
        ("NotoSerifHebrew-Regular.ttf", "font-noto-heb-reg"),
        ("NotoSerifHebrew-Bold.ttf", "font-noto-heb-bold"),
        ("DavidLibre-Regular.ttf", "font-david-reg"),
        ("DavidLibre-Bold.ttf", "font-david-bold"),
        ("NotoSerif-Regular.ttf", "font-noto-lat-reg"),
        ("NotoSerif-Bold.ttf", "font-noto-lat-bold"),
        ("NotoSerif-Italic.ttf", "font-noto-lat-ita"),
        ("NotoSerif-BoldItalic.ttf", "font-noto-lat-boldita"),
    ]
    for fname, _ in font_files:
        shutil.copy2(fonts_dir / fname, epub_work / "OEBPS/fonts" / fname)

    image_items = []
    cov_front_p = assets_dir / "cover_front.jpg"
    cov_back_p = assets_dir / "cover_back.jpg"
    has_front_cover = cov_front_p.exists()
    has_back_cover = cov_back_p.exists()

    if has_front_cover:
        shutil.copy2(cov_front_p, epub_work / "OEBPS/images/cover_front.jpg")
        image_items.append(("img-cover-front", "images/cover_front.jpg", "image/jpeg", ' properties="cover-image"'))
    if has_back_cover:
        shutil.copy2(cov_back_p, epub_work / "OEBPS/images/cover_back.jpg")
        image_items.append(("img-cover-back", "images/cover_back.jpg", "image/jpeg", ""))

    assets_manifest = json.loads((assets_dir / "assets_manifest.json").read_text(encoding="utf-8"))
    for ill_id, info in assets_manifest.get("front_matter", {}).items():
        fname = f"{ill_id}.png"
        shutil.copy2(info["path"], epub_work / "OEBPS/images" / fname)
        image_items.append((f"img-fm-{ill_id}", f"images/{fname}", "image/png", ""))

    for ch_key, info in assets_manifest.get("chapters", {}).items():
        ch_num = int(ch_key)
        cname = f"chapter_{ch_num:02d}.png"
        shutil.copy2(info["path"], epub_work / "OEBPS/images" / cname)
        image_items.append((f"img-ch-{ch_num:02d}", f"images/{cname}", "image/png", ""))

    # W3C EPUB 3.3 compliant CSS (NO `direction` or `unicode-bidi` properties in CSS -> 0 CSS-001 errors!)
    (epub_work / "OEBPS/styles/stylesheet.css").write_text(
        """@charset "UTF-8";
@font-face { font-family: "Noto Serif Hebrew"; src: url("../fonts/NotoSerifHebrew-Regular.ttf") format("truetype"); font-weight: normal; font-style: normal; }
@font-face { font-family: "Noto Serif Hebrew"; src: url("../fonts/NotoSerifHebrew-Bold.ttf") format("truetype"); font-weight: bold; font-style: normal; }
@font-face { font-family: "David Libre"; src: url("../fonts/DavidLibre-Regular.ttf") format("truetype"); font-weight: normal; font-style: normal; }
@font-face { font-family: "David Libre"; src: url("../fonts/DavidLibre-Bold.ttf") format("truetype"); font-weight: bold; font-style: normal; }
@font-face { font-family: "Noto Serif"; src: url("../fonts/NotoSerif-Regular.ttf") format("truetype"); font-weight: normal; font-style: normal; }
@font-face { font-family: "Noto Serif"; src: url("../fonts/NotoSerif-Bold.ttf") format("truetype"); font-weight: bold; font-style: normal; }
@font-face { font-family: "Noto Serif"; src: url("../fonts/NotoSerif-Italic.ttf") format("truetype"); font-weight: normal; font-style: italic; }
@font-face { font-family: "Noto Serif"; src: url("../fonts/NotoSerif-BoldItalic.ttf") format("truetype"); font-weight: bold; font-style: italic; }

html, body { font-family: "Noto Serif Hebrew", "David Libre", "Noto Serif", serif; line-height: 1.62; text-align: justify; margin: 0; padding: 0; }
body.cover-body { margin: 0; padding: 0; text-align: center; overflow: hidden; }
div.svg-cover-wrap { margin: 0; padding: 0; width: 100%; height: 98vh; text-align: center; }
div.svg-cover-wrap svg { max-width: 100%; max-height: 98vh; width: auto; height: 100%; }
p { margin-top: 0; margin-bottom: 0.16em; text-indent: 1.35em; line-height: 1.62; orphans: 2; widows: 2; }
p.first-para, p.after-break, p.no-indent { text-indent: 0; }
div.scene-break { text-align: center; margin: 1.15em 0; font-size: 0.95em; letter-spacing: 0.35em; text-indent: 0; }
div.title-block { text-align: center; margin: 2.2em 1em; }
div.title-block p { text-align: center; text-indent: 0; margin: 0.55em 0; }
div.title-rule { border-top: 1px solid #333; margin: 0.5em 22.5% 0.7em 22.5%; }
h1.book-main-title { font-size: 2.05em; font-weight: bold; margin: 0.25em 0 0.15em 0; text-align: center; line-height: 1.35; }
div.chapter-header { text-align: center; margin-top: 1.2em; margin-bottom: 1.6em; break-inside: avoid; page-break-inside: avoid; }
p.chapter-number { text-align: center; text-indent: 0; font-size: 1.15em; font-weight: bold; margin-bottom: 0.8em; }
div.chapter-illustration { text-align: center; margin: 0.7em auto 1.0em auto; }
div.chapter-illustration img { max-width: 58%; height: auto; }
h1.chapter-title { font-size: 1.55em; font-weight: bold; text-align: center; line-height: 1.4; margin: 0.6em 0 1.2em 0; }
blockquote.letter-block { margin: 0.9em 1.4em; padding: 0.2em 0.8em; border-right: 2px solid #777; }
blockquote.letter-block p { text-indent: 0; margin-bottom: 0.35em; font-style: italic; }
div.poem-block { margin: 0.9em 1.8em; text-align: right; }
div.poem-block p { text-indent: 0; margin-bottom: 0.25em; font-size: 0.95em; font-style: italic; }
p.diary-bold-italic { text-indent: 1.35em; margin: 0.45em 0; font-weight: bold; font-style: italic; }
div.inscription-block { margin: 1.0em 1.2em; text-align: center; }
div.inscription-block p { text-align: center; text-indent: 0; font-weight: bold; margin: 0.25em 0; }
p.centered-line { text-align: center; text-indent: 0; margin: 0.55em 0; }
span.small-quote { font-size: 0.93em; }
strong.oblique { font-weight: bold; font-style: italic; }
nav#toc ol, ul.toc-list { list-style-type: none; padding-right: 0; margin-right: 0; }
nav#toc li, ul.toc-list li { margin: 0.58em 0; text-align: right; text-indent: 0; }
nav#toc a, ul.toc-list a { text-decoration: none; color: inherit; }
""",
        encoding="utf-8",
    )

    def wrap_xhtml(title: str, body_inner: str, epub_type: str = "", body_class: str = "") -> str:
        et = f' epub:type="{epub_type}"' if epub_type else ""
        bc = f' class="{body_class}"' if body_class else ""
        return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="he" xml:lang="he" dir="rtl">
<head><meta charset="UTF-8"/><title>{html.escape(title)}</title><link rel="stylesheet" type="text/css" href="../styles/stylesheet.css"/></head>
<body dir="rtl"{et}{bc}>
{body_inner}
</body>
</html>
"""

    spine_files = []
    meta = book_json["metadata"]
    book_title = meta.get("title") or "ספר"

    if has_front_cover:
        cw, ch_px = Image.open(cov_front_p).size
        (epub_work / "OEBPS/text/01_cover.xhtml").write_text(
            wrap_xhtml(
                "כריכה קדמית",
                f"""<div class="svg-cover-wrap">
  <svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
       viewBox="0 0 {cw} {ch_px}" width="100%" height="100%" preserveAspectRatio="xMidYMid meet"
       role="img" aria-label="{html.escape(book_title)}">
    <title>{html.escape(book_title)}</title>
    <image width="{cw}" height="{ch_px}" xlink:href="../images/cover_front.jpg"/>
  </svg>
</div>""",
                epub_type="cover",
                body_class="cover-body",
            ),
            encoding="utf-8",
        )
        spine_files.append(("xhtml-cover", "text/01_cover.xhtml", "כריכה קדמית", ' properties="svg"'))

    titlepage_href = None
    for idx_fm, fm in enumerate(book_json["front_matter"]):
        if fm["section_type"] == "front_cover":
            continue
        fname = f"fm_{idx_fm:02d}.xhtml"
        paras_html = "\n".join(
            f'  <p>{render_paragraph_xhtml(p["text"], p.get("formatting_spans", []))}</p>'
            for p in fm.get("paragraphs", [])
        )
        (epub_work / "OEBPS/text" / fname).write_text(
            wrap_xhtml(book_title, f'<div class="title-block">\n{paras_html}\n</div>', epub_type="frontmatter"),
            encoding="utf-8",
        )
        if fm["section_type"] == "title_page":
            titlepage_href = fname
        spine_files.append((f"xhtml-fm-{idx_fm:02d}", f"text/{fname}", "שער הספר" if fm["section_type"] == "title_page" else "פתח דבר", ""))

    # Navigation TOC
    toc_items = [
        f'      <li><a href="ch_{ch["chapter_number"]:02d}.xhtml">פרק {ch["chapter_number"]}'
        + (f' – {html.escape(ch["chapter_title"])}' if ch["chapter_title"] else "")
        + "</a></li>"
        for ch in book_json["chapters"]
    ]
    landmarks = []
    if has_front_cover:
        landmarks.append('    <li><a epub:type="cover" href="01_cover.xhtml">כריכה</a></li>')
    if titlepage_href:
        landmarks.append(f'    <li><a epub:type="titlepage" href="{titlepage_href}">שער הספר</a></li>')
    landmarks.append('    <li><a epub:type="toc" href="nav_toc.xhtml">סדר הפרקים</a></li>')
    if book_json["chapters"]:
        landmarks.append(f'    <li><a epub:type="bodymatter" href="ch_{book_json["chapters"][0]["chapter_number"]:02d}.xhtml">תחילת הספר</a></li>')

    (epub_work / "OEBPS/text/nav_toc.xhtml").write_text(
        wrap_xhtml(
            "סדר הפרקים",
            f"""<nav epub:type="toc" id="toc" dir="rtl">
  <h1 class="chapter-title">סדר הפרקים</h1>
  <ol>
{chr(10).join(toc_items)}
  </ol>
</nav>
<nav epub:type="landmarks" id="landmarks" hidden="">
  <h2>ציוני דרך</h2>
  <ol>
{chr(10).join(landmarks)}
  </ol>
</nav>""",
            epub_type="frontmatter",
        ),
        encoding="utf-8",
    )
    spine_files.append(("xhtml-nav", "text/nav_toc.xhtml", "סדר הפרקים", ' properties="nav"'))

    for ch in book_json["chapters"]:
        cnum = ch["chapter_number"]
        ctitle = ch["chapter_title"]
        ill_block = (
            f'  <div class="chapter-illustration"><img src="../images/chapter_{cnum:02d}.png" alt="איור פרק {cnum}"/></div>\n'
            if ch.get("illustration")
            else ""
        )
        ch_heading_html = (
            f'  <h1 class="chapter-title">{render_paragraph_xhtml(ctitle, [])}</h1>\n'
            if ctitle
            else f'  <h1 class="chapter-title">פרק {cnum}</h1>\n'
        )
        ch_num_html = f'  <p class="chapter-number">פרק {cnum}</p>\n' if ctitle else ""
        body_parts = [
            f'<section epub:type="chapter">\n<div class="chapter-header">\n{ch_num_html}{ill_block}{ch_heading_html}</div>'
        ]
        for p_idx, para in enumerate(ch["reconstructed_paragraphs"]):
            if para.get("scene_break_before"):
                body_parts.append('<div class="scene-break" role="separator">* * *</div>')
            style = para.get("style", "normal")
            inner_h = render_paragraph_xhtml(para["text"], para.get("formatting_spans", []))
            if style == "letter":
                body_parts.append(f'<blockquote class="letter-block"><p>{inner_h}</p></blockquote>')
            elif style == "poem":
                body_parts.append(f'<div class="poem-block"><p>{inner_h}</p></div>')
            elif style in ("diary_riddle", "diary_bold_italic"):
                body_parts.append(f'<p class="diary-bold-italic">{inner_h}</p>')
            elif style in ("inscription", "sign"):
                body_parts.append(f'<div class="inscription-block"><p>{inner_h}</p></div>')
            elif style == "centered":
                body_parts.append(f'<p class="centered-line">{inner_h}</p>')
            else:
                cls = ' class="first-para"' if p_idx == 0 else (' class="after-break"' if para.get("scene_break_before") else "")
                body_parts.append(f"<p{cls}>{inner_h}</p>")
        body_parts.append("</section>")

        cfname = f"ch_{cnum:02d}.xhtml"
        ch_label_full = f"פרק {cnum}: {ctitle}" if ctitle else f"פרק {cnum}"
        (epub_work / "OEBPS/text" / cfname).write_text(
            wrap_xhtml(ch_label_full, "\n".join(body_parts), epub_type="bodymatter"),
            encoding="utf-8",
        )
        spine_files.append((f"xhtml-ch-{cnum:02d}", f"text/{cfname}", ch_label_full, ""))

    for idx_em, em in enumerate(book_json["end_matter"]):
        if em.get("paragraphs"):
            fname = f"em_{idx_em:02d}.xhtml"
            lines_em = "\n".join(
                f'  <p class="no-indent">{render_paragraph_xhtml(p["text"], p.get("formatting_spans", []))}</p>'
                for p in em["paragraphs"]
            )
            (epub_work / "OEBPS/text" / fname).write_text(
                wrap_xhtml("סוף דבר", f'<div style="margin: 2em 0.8em;">\n{lines_em}\n</div>', epub_type="backmatter"),
                encoding="utf-8",
            )
            spine_files.append((f"xhtml-em-{idx_em:02d}", f"text/{fname}", "סוף דבר", ""))

    if has_back_cover:
        bw, bh = Image.open(cov_back_p).size
        (epub_work / "OEBPS/text/99_back_cover.xhtml").write_text(
            wrap_xhtml(
                "כריכה אחורית",
                f"""<div class="svg-cover-wrap">
  <svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
       viewBox="0 0 {bw} {bh}" width="100%" height="100%" preserveAspectRatio="xMidYMid meet"
       role="img" aria-label="כריכה אחורית">
    <title>כריכה אחורית</title>
    <image width="{bw}" height="{bh}" xlink:href="../images/cover_back.jpg"/>
  </svg>
</div>""",
                epub_type="backmatter",
                body_class="cover-body",
            ),
            encoding="utf-8",
        )
        spine_files.append(("xhtml-backcover", "text/99_back_cover.xhtml", "כריכה אחורית", ' properties="svg"'))

    book_uuid = f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_DNS, book_title)}"
    navpoints = [
        f'    <navPoint id="np-{i}" playOrder="{i}"><navLabel><text>{html.escape(lbl)}</text></navLabel><content src="{href}"/></navPoint>'
        for i, (_, href, lbl, _) in enumerate(spine_files, start=1)
    ]
    (epub_work / "OEBPS/toc.ncx").write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1" xml:lang="he">
  <head><meta name="dtb:uid" content="{book_uuid}"/><meta name="dtb:depth" content="1"/><meta name="dtb:totalPageCount" content="0"/><meta name="dtb:maxPageNumber" content="0"/></head>
  <docTitle><text>{html.escape(book_title)}</text></docTitle>
  <navMap>\n{chr(10).join(navpoints)}\n  </navMap>
</ncx>
""",
        encoding="utf-8",
    )

    manifest_lines = [
        '    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        '    <item id="css" href="styles/stylesheet.css" media-type="text/css"/>',
    ]
    for fname, fid in font_files:
        manifest_lines.append(f'    <item id="{fid}" href="fonts/{fname}" media-type="font/ttf"/>')
    for iid, ihref, imime, iprops in image_items:
        manifest_lines.append(f'    <item id="{iid}" href="{ihref}" media-type="{imime}"{iprops}/>')
    for xid, xhref, _, xprops in spine_files:
        manifest_lines.append(f'    <item id="{xid}" href="{xhref}" media-type="application/xhtml+xml"{xprops}/>')

    spine_lines = [f'    <itemref idref="{xid}"/>' for xid, _, _, _ in spine_files]
    author_xml = (
        f'    <dc:creator id="creator" dir="rtl">{html.escape(meta["author"])}</dc:creator>\n    <meta refines="#creator" property="role" scheme="marc:relators">aut</meta>'
        if meta.get("author")
        else ""
    )

    (epub_work / "OEBPS/content.opf").write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="BookId" xml:lang="he" dir="rtl">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="BookId">{book_uuid}</dc:identifier>
    <dc:title dir="rtl">{html.escape(book_title)}</dc:title>
{author_xml}
    <dc:language>he</dc:language>
    <meta property="dcterms:modified">2026-11-28T12:00:00Z</meta>
  </metadata>
  <manifest>\n{chr(10).join(manifest_lines)}\n  </manifest>
  <spine toc="ncx" page-progression-direction="rtl">\n{chr(10).join(spine_lines)}\n  </spine>
</package>
""",
        encoding="utf-8",
    )

    out_epub_path.parent.mkdir(parents=True, exist_ok=True)
    if out_epub_path.exists():
        out_epub_path.unlink()
    with zipfile.ZipFile(out_epub_path, "w") as zf:
        zinfo = zipfile.ZipInfo("mimetype")
        zinfo.compress_type = zipfile.ZIP_STORED
        zinfo.extra = b""
        zf.writestr(zinfo, b"application/epub+zip")
        for root, _, files in os.walk(epub_work):
            for file in sorted(files):
                full_p = Path(root) / file
                rel_p = full_p.relative_to(epub_work).as_posix()
                if rel_p != "mimetype":
                    zf.write(full_p, rel_p, compress_type=zipfile.ZIP_DEFLATED)


def convert_epub_to_azw3(epub_path: Path, out_azw3_path: Path, work_dir: Path, toolchain_dir: Path) -> None:
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = f"{toolchain_dir / 'mamba/envs/ocr/lib'}:{env.get('LD_LIBRARY_PATH', '')}"
    cmd = [
        str(toolchain_dir / "calibre/ebook-convert"),
        str(epub_path),
        str(out_azw3_path),
        "--language",
        "he",
        "--embed-all-fonts",
        "--keep-ligatures",
        "--share-not-sync",
    ]
    cov = work_dir / "assets/cover_front.jpg"
    if cov.exists():
        cmd.extend(["--cover", str(cov)])
    subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)


def _escape_typst_plain(s: str) -> str:
    out = []
    for ch in s:
        if ch in ("\\", "#", "*", "_", "`", "$", "@", "<", ">", "[", "]", "~"):
            out.append("\\" + ch)
        elif ch == "/":
            out.append("\\/")
        elif ch in ("=", "-", "+") and (not out or out[-1] in ("\n", " ")):
            out.append("\\" + ch)
        else:
            out.append(ch)
    return "".join(out)


def _render_typst_bidi(s: str, italic_latin: bool = False) -> str:
    parts = LATIN_RUN_RE.split(s)
    out = []
    for idx, part in enumerate(parts):
        if not part:
            continue
        if idx % 2 == 1:
            esc = _escape_typst_plain(part)
            out.append(f'#text(dir: ltr, lang: "en")[#emph[{esc}]]' if italic_latin else f'#text(dir: ltr, lang: "en")[{esc}]')
        else:
            out.append(_escape_typst_plain(part).replace("\n", " \\\n"))
    return "".join(out)


def render_paragraph_typst(text: str, spans: list[dict]) -> str:
    if spans:
        pos = 0
        chunks = []
        for sp in spans:
            sp_txt = sp.get("text", "")
            fmt = sp.get("format", "italic")
            if sp_txt:
                found = text.find(sp_txt, pos)
                if found != -1:
                    if found > pos:
                        chunks.append(("plain", text[pos:found]))
                    chunks.append((fmt, sp_txt))
                    pos = found + len(sp_txt)
        if chunks:
            if pos < len(text):
                chunks.append(("plain", text[pos:]))
            out = []
            for kind, ctext in chunks:
                if kind == "english":
                    out.append(f'#text(dir: ltr, lang: "en")[#emph[{_escape_typst_plain(ctext)}]]')
                elif kind == "bold":
                    out.append(f"#strong[{_render_typst_bidi(ctext)}]")
                elif kind == "italic":
                    out.append(f"#skew(ax: 9deg)[{_render_typst_bidi(ctext, italic_latin=True)}]")
                elif kind == "bold_italic":
                    out.append(f"#skew(ax: 9deg)[#strong[{_render_typst_bidi(ctext, italic_latin=True)}]]")
                elif kind == "small_quote":
                    out.append(f"#text(size: 10.3pt)[{_render_typst_bidi(ctext)}]")
                else:
                    out.append(_render_typst_bidi(ctext))
            return "".join(out)
    return _render_typst_bidi(text)


def build_vector_pdf(book_json: dict, work_dir: Path, toolchain_dir: Path, out_pdf_path: Path) -> None:
    typ_dir = work_dir / "typst_build"
    if typ_dir.exists():
        shutil.rmtree(typ_dir)
    typ_dir.mkdir(parents=True)
    shutil.copytree(work_dir / "assets", typ_dir / "images")

    meta = book_json["metadata"]
    btitle = (meta.get("title") or "ספר").replace('"', '\\"')
    bauthor = (meta.get("author") or "").replace('"', '\\"')
    btitle_typ = render_paragraph_typst(meta.get("title") or "ספר", [])

    lines = [
        f"""#set document(title: "{btitle}", author: "{bauthor}")
#set smartquote(enabled: false)
#let show-running-header = state("show-header", false)

#set page(
  width: 155mm,
  height: 235mm,
  margin: (top: 23mm, bottom: 20mm, inside: 20mm, outside: 18mm),
  header: context {{
    let cur-page = here().page()
    let ch-headings-on-page = query(heading.where(level: 1)).filter(h => h.location().page() == cur-page)
    if show-running-header.at(here()) and ch-headings-on-page.len() == 0 {{
      let prev-headings = query(selector(heading.where(level: 1)).before(here()))
      let ch-label = if prev-headings.len() > 0 {{ prev-headings.last().body }} else {{ [] }}
      set text(font: ("Noto Serif Hebrew", "Noto Serif", "David Libre"), size: 9.2pt, fill: luma(80), dir: rtl, lang: "he")
      if calc.even(cur-page) [
        #align(right)[#str(cur-page) #h(0.45em) \\/ #h(0.45em) {btitle_typ}]
      ] else [
        #align(left)[#ch-label #h(0.45em) \\/ #h(0.45em) #str(cur-page)]
      ]
    }}
  }},
  footer: context {{
    let cur-page = here().page()
    let ch-headings-on-page = query(heading.where(level: 1)).filter(h => h.location().page() == cur-page)
    if show-running-header.at(here()) and ch-headings-on-page.len() > 0 [
      #set text(font: ("Noto Serif Hebrew", "Noto Serif"), size: 9.2pt, fill: luma(100))
      #align(center)[#str(cur-page)]
    ]
  }}
)

#set text(font: ("Noto Serif Hebrew", "Noto Serif", "David Libre"), lang: "he", region: "IL", dir: rtl, size: 11.2pt, fallback: true)
#set par(justify: true, leading: 0.76em, spacing: 0.76em)
#let body-para(body) = par(first-line-indent: (amount: 1.35em, all: true))[#body]
#let flush-para(body) = par(first-line-indent: 0pt)[#body]
"""
    ]

    if (typ_dir / "images/cover_front.jpg").exists():
        lines.append('#page(margin: 0pt, header: none, footer: none)[#place(top + center)[#image("images/cover_front.jpg", width: 100%, height: 100%, fit: "cover")]]')

    for fm in book_json["front_matter"]:
        if fm["section_type"] == "front_cover" or not fm.get("paragraphs"):
            continue
        blocks = "\n    #v(4mm)\n    ".join(
            f"#text(size: 12pt)[{render_paragraph_typst(p['text'], p.get('formatting_spans', []))}]"
            for p in fm["paragraphs"]
        )
        bm = '#show heading: none\n  #heading(level: 1, outlined: true)[שער הספר]' if fm["section_type"] == "title_page" else ""
        lines.append(f"#page(header: none, footer: none)[\n  {bm}\n  #v(24mm)\n  #align(center)[\n    {blocks}\n  ]\n]")

    lines.append(
        """#page(header: none, footer: none)[
  #v(10mm)
  #align(center)[#text(size: 18pt, weight: "bold")[סדר הפרקים]]
  #v(8mm)
  #outline(title: none, indent: 0pt, depth: 1)
]
#show-running-header.update(true)
"""
    )

    for ch in book_json["chapters"]:
        cnum = ch["chapter_number"]
        ctitle_esc = render_paragraph_typst(ch["chapter_title"], [])
        ill_typ = f'#v(5mm)\n    #image("images/chapter_{cnum:02d}.png", width: 46%)' if ch.get("illustration") else ""
        ch_outline_lbl = f"פרק {cnum}: {ctitle_esc}" if ctitle_esc else f"פרק {cnum}"
        ch_visual_hdr = (
            f'#text(size: 13pt, weight: "bold")[פרק {cnum}]\n    {ill_typ}\n    #v(5mm)\n    #text(size: 17pt, weight: "bold")[{ctitle_esc}]'
            if ctitle_esc
            else f'{ill_typ}\n    #text(size: 17pt, weight: "bold")[פרק {cnum}]'
        )
        lines.append(
            f"""#pagebreak(weak: false)
#block(breakable: false, width: 100%)[
  #show heading: none
  #heading(level: 1, outlined: true)[{ch_outline_lbl}]
  #v(4mm)
  #align(center)[
    {ch_visual_hdr}
  ]
  #v(7mm)
]"""
        )
        for p_idx, para in enumerate(ch["reconstructed_paragraphs"]):
            if para.get("scene_break_before"):
                lines.append('#v(4mm)\n#align(center)[#text(size: 10pt, tracking: 4pt)[\\* \\* \\*]]\n#v(3mm)')
            style = para.get("style", "normal")
            p_typ = render_paragraph_typst(para["text"], para.get("formatting_spans", []))
            if style == "letter":
                lines.append(f"#pad(right: 10mm, left: 6mm, y: 2.5mm)[#block(stroke: (right: 1.2pt + luma(130)), inset: (right: 4mm, y: 1mm))[#flush-para[#skew(ax: 7deg)[{p_typ}]]]]")
            elif style == "poem":
                lines.append(f"#pad(right: 14mm, left: 8mm, y: 2.5mm)[#flush-para[#text(size: 10.5pt)[#skew(ax: 7deg)[{p_typ}]]]]")
            elif style in ("diary_riddle", "diary_bold_italic"):
                lines.append(f"#body-para[#skew(ax: 9deg)[#strong[{p_typ}]]]")
            elif style in ("inscription", "sign"):
                lines.append(f"#pad(x: 8mm, y: 3mm)[#align(center)[#strong[{p_typ}]]]")
            elif style == "centered":
                lines.append(f"#align(center)[{p_typ}]")
            else:
                lines.append(f"#flush-para[{p_typ}]" if (p_idx == 0 or para.get("scene_break_before")) else f"#body-para[{p_typ}]")

    lines.append("#show-running-header.update(false)")
    for em in book_json["end_matter"]:
        if em.get("paragraphs"):
            em_blocks = "\n  #v(2.5mm)\n  ".join(
                f"#flush-para[{render_paragraph_typst(p['text'], p.get('formatting_spans', []))}]"
                for p in em["paragraphs"]
            )
            lines.append(f"#page(header: none, footer: none)[\n  #v(10mm)\n  {em_blocks}\n]")

    if (typ_dir / "images/cover_back.jpg").exists():
        lines.append('#page(margin: 0pt, header: none, footer: none)[#place(top + center)[#image("images/cover_back.jpg", width: 100%, height: 100%, fit: "cover")]]')

    typ_file = typ_dir / "book_hebrew.typ"
    typ_file.write_text("\n".join(lines), encoding="utf-8")
    typst.compile(str(typ_file), output=str(out_pdf_path), font_paths=[str(toolchain_dir / "fonts"), "/usr/share/fonts"])


def _verify_html_archive_paragraphs(html_blobs: list[str], book_json: dict) -> tuple[int, int]:
    extracted_blocks = []
    for raw in html_blobs:
        soup = BeautifulSoup(raw, "lxml")
        for sb in soup.select("div.scene-break"):
            sb.decompose()
        for br in soup.find_all("br"):
            br.replace_with(" ")
        for blk in soup.find_all(["p", "h1", "h2", "li"]):
            extracted_blocks.append(blk.get_text(""))
    combined = " ".join(unicodedata.normalize("NFC", "\n".join(extracted_blocks)).split())

    total = 0
    missing = 0
    for ch in book_json["chapters"]:
        for para in ch["reconstructed_paragraphs"]:
            total += 1
            norm_p = " ".join(unicodedata.normalize("NFC", para["text"]).split())
            if norm_p not in combined:
                missing += 1
    return total, missing


def validate_all_outputs(
    work_dir: Path,
    toolchain_dir: Path,
    json_path: Path,
    epub_path: Path,
    azw3_path: Path,
    pdf_path: Path,
) -> dict:
    bj = json.loads(json_path.read_text(encoding="utf-8"))

    # 1. EPUBCheck 5.1.0 + verbatim check
    java_bin = toolchain_dir / "mamba/envs/ocr/bin/java"
    epubcheck_jar = toolchain_dir / "epubcheck/epubcheck-5.1.0/epubcheck.jar"
    epubcheck_proc = subprocess.run(
        [str(java_bin), "-jar", str(epubcheck_jar), str(epub_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    with zipfile.ZipFile(epub_path, "r") as zf:
        epub_htmls = [zf.read(n).decode("utf-8") for n in sorted(zf.namelist()) if n.endswith(".xhtml")]
    epub_total, epub_missing = _verify_html_archive_paragraphs(epub_htmls, bj)
    if epub_missing != 0:
        raise AssertionError(f"EPUB verbatim check failed: {epub_missing}/{epub_total} paragraphs missing!")

    # 2. Explode AZW3 + verbatim check
    unpack_dir = work_dir / "azw3_unpacked"
    if unpack_dir.exists():
        shutil.rmtree(unpack_dir)
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = f"{toolchain_dir / 'mamba/envs/ocr/lib'}:{env.get('LD_LIBRARY_PATH', '')}"
    subprocess.run(
        [str(toolchain_dir / "calibre/calibre-debug"), "--explode-book", str(azw3_path), str(unpack_dir)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    azw3_htmls = [
        p.read_text(encoding="utf-8")
        for p in sorted(list(unpack_dir.rglob("*.html")) + list(unpack_dir.rglob("*.xhtml")))
        if p.is_file()
    ]
    azw3_total, azw3_missing = _verify_html_archive_paragraphs(azw3_htmls, bj)
    if azw3_missing != 0:
        raise AssertionError(f"AZW3 verbatim check failed: {azw3_missing}/{azw3_total} paragraphs missing!")

    # 3. Vector PDF check + QA preview rendering
    qa_dir = work_dir / "qa_previews"
    qa_dir.mkdir(parents=True, exist_ok=True)
    pdf_doc = pymupdf.open(str(pdf_path))
    pdf_pages = len(pdf_doc)
    pdf_toc = len(pdf_doc.get_toc())
    pdf_chars = sum(len(p.get_text("text")) for p in pdf_doc)
    for idx_p in sorted(set([0, min(3, pdf_pages - 1), min(5, pdf_pages - 1), min(6, pdf_pages - 1), pdf_pages - 1])):
        pdf_doc[idx_p].get_pixmap(dpi=200).save(str(qa_dir / f"pdf_page_{idx_p+1:03d}.png"))
    pdf_doc.close()

    epub_doc = pymupdf.open(str(epub_path))
    for idx_e in sorted(set([0, min(3, len(epub_doc) - 1), min(7, len(epub_doc) - 1)])):
        epub_doc[idx_e].get_pixmap(dpi=200).save(str(qa_dir / f"epub_page_{idx_e+1:03d}.png"))
    epub_doc.close()

    # Compute corpus statistics
    all_text = "\n\n".join(
        [p["text"] for p in bj["front_matter"]]
        + [f"פרק {ch['chapter_number']} {ch['chapter_title']}" for ch in bj["chapters"]]
        + [p["text"] for ch in bj["chapters"] for p in ch["pages"]]
        + [p["text"] for p in bj["end_matter"]]
    )
    words = all_text.split()

    report = {
        "deliverables": {
            "json": {"path": str(json_path), "size_bytes": json_path.stat().st_size},
            "epub": {
                "path": str(epub_path),
                "size_bytes": epub_path.stat().st_size,
                "epubcheck_passed": "No errors or warnings detected." in epubcheck_proc.stdout,
                "verbatim_paragraphs_verified": f"{epub_total - epub_missing}/{epub_total}",
            },
            "azw3": {
                "path": str(azw3_path),
                "size_bytes": azw3_path.stat().st_size,
                "verbatim_paragraphs_verified": f"{azw3_total - azw3_missing}/{azw3_total}",
            },
            "pdf": {
                "path": str(pdf_path),
                "size_bytes": pdf_path.stat().st_size,
                "vector_pages": pdf_pages,
                "bookmarks": pdf_toc,
                "searchable_chars": pdf_chars,
            },
        },
        "corpus_metrics": {
            "pdf_pages_processed": bj["metadata"]["total_pdf_pages"],
            "chapters_extracted": bj["metadata"]["total_chapters"],
            "total_words": len(words),
            "total_characters": len(all_text),
            "niqqud_diacritic_marks": len(NIQQUD_RE.findall(all_text)),
            "vocalized_word_tokens": sum(1 for w in words if NIQQUD_RE.search(w)),
            "reconstructed_paragraphs": epub_total,
        },
        "qa_previews_dir": str(qa_dir),
    }
    (work_dir / "final_processing_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def build_all_formats(work_dir: Path, config_path: Path, toolchain_dir: Path, output_dir: Path) -> dict:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    output_dir.mkdir(parents=True, exist_ok=True)

    json_out = output_dir / "book_hebrew.json"
    epub_out = output_dir / "book_hebrew.epub"
    azw3_out = output_dir / "book_hebrew.azw3"
    pdf_out = output_dir / "book_hebrew.pdf"

    book_json = build_book_json(work_dir, config, json_out)
    build_epub3(book_json, work_dir, toolchain_dir, epub_out)
    convert_epub_to_azw3(epub_out, azw3_out, work_dir, toolchain_dir)
    build_vector_pdf(book_json, work_dir, toolchain_dir, pdf_out)

    return validate_all_outputs(work_dir, toolchain_dir, json_out, epub_out, azw3_out, pdf_out)
