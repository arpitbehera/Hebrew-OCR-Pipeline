# Multi-Format Hebrew E-Book & Vector PDF Publishing Guide

Generating professional RTL Hebrew e-books (`EPUB 3.3`, `Kindle AZW3/KF8`) and searchable vector PDFs (`book_hebrew.pdf`) requires navigating strict format-specific rules that trip up generic LTR toolchains. All of these rules are codified inside [`pipeline/publishers.py`](../pipeline/publishers.py).

---

## 1. OpenType Hebrew Font Requirements (`GPOS` `mark` & `mkmk`)

- **License**: Only embed fonts whose license explicitly permits bundling/redistribution inside e-books—such as **SIL Open Font License (OFL 1.1)** fonts (`Noto Serif Hebrew`, `David Libre`, `Frank Ruhl Libre`, `Noto Serif`). Never embed proprietary Windows system fonts (`David.ttf`, `FrankRuehl.ttf`, `Arial.ttf`).
- **Diacritic Positioning (`GPOS`)**: When a Hebrew letter carries **both** a dagesh or shin/sin dot **and** a vowel mark (e.g., `שֶׁ`, `בַּ`, `פְּ`, `ווֹלְדֱמוֹרְט`), the font MUST contain both OpenType `GPOS` **`mark`** (Mark-to-Base) and **`mkmk`** (Mark-to-Mark) lookup tables; otherwise marks overlap or clip.
- **Static vs. Variable Fonts**:
  - Many e-readers (older Kindle Paperwhite/Voyage/Oasis KF8 renderers and legacy EPUB readers) fail on Variable Fonts (`[wdth,wght].ttf`).
  - Always instantiate **static** `.ttf` weights (`Regular 400`, `Bold 700`, `Italic 400`, `BoldItalic 700`) using `fontTools.varLib.instancer.instantiateVariableFont(..., updateFontNames=True)` so `nameID 1` (Family), `nameID 2` (Subfamily), `OS/2.usWeightClass`, and `head.macStyle` are distinct and valid!
  - Register those `.ttf` files in `~/.local/share/fonts/` (`fc-cache -f`) **and** inside `OEBPS/fonts/` using the exact internal OpenType family name (with spaces, e.g., `"Noto Serif Hebrew"`, `"David Libre"`, `"Noto Serif"`) so Calibre `--embed-all-fonts` embeds every weight cleanly.

---

## 2. W3C EPUB 3.3 (`book_hebrew.epub`) — Zero-Error `epubcheck` Rules

Official W3C `epubcheck 5.1+` enforces strict EPUB 3.3 rules that differ from HTML5/EPUB 2:

1. **NO `direction` or `unicode-bidi` in CSS (`ERROR CSS-001`)**:
   - W3C EPUB 3.3 forbids `direction: rtl;` and `unicode-bidi: embed;` inside `.css` stylesheets!
   - Instead, declare `lang="he" xml:lang="he" dir="rtl"` on `<html>`, `dir="rtl"` on `<body>` and `<nav>`, `dir="rtl"` + `page-progression-direction="rtl"` in `content.opf`, and `<bdi dir="ltr" xml:lang="en" lang="en">` on inline Latin runs.
2. **NO Legacy OPF2 `<meta name="...">` Attributes in Clean EPUB 3.3**:
   - Mark the cover image in `<manifest>` via `properties="cover-image"` on `<item id="img-cover-front" .../>` rather than legacy `<meta name="cover" .../>`.
   - Declare `properties="svg"` on any XHTML spine item containing inline `<svg>` (such as responsive full-viewport front/back cover wrappers) and `properties="nav"` on the TOC navigation document.
3. **RTL-Safe Centered Rules**:
   - In several RTL EPUB renderers (including MuPDF), `<hr style="width: 55%; margin: 0 auto"/>` aligns left rather than center. Use `<div class="title-rule"></div>` with symmetric percentage horizontal margins (`margin: 0.5em 22.5% 0.7em 22.5%; border-top: 1px solid #333;`), which centers mathematically in both LTR and RTL on 100% of renderers.
4. **Mimetype Zip Entry**:
   - `mimetype` (`application/epub+zip`) MUST be the very first file in the ZIP archive, stored uncompressed (`ZIP_STORED`) with empty extra-field bytes (`zinfo.extra = b""`).

---

## 3. Kindle AZW3 / KF8 (`book_hebrew.azw3`)

- Convert from the EPUB 3 package using Calibre `ebook-convert ... book_hebrew.azw3 --language he --cover cover_front.jpg --embed-all-fonts --keep-ligatures --share-not-sync` (with `LD_LIBRARY_PATH` including the micromamba `lib` directory on headless Linux/WSL).
- Use relative CSS font sizes (`em` / `%`) and generous `line-height: 1.62` (never fixed `px` body text) so Kindle's native font-size, line-spacing, and margin sliders work seamlessly and niqqud never clips vertically.
- **Round-Trip Verification**:
  - Explode `book_hebrew.azw3` with `calibre-debug --explode-book` and extract paragraph text using BeautifulSoup `blk.get_text("")` (empty separator `""` per block—never `soup.get_text("\n")`, which inserts false whitespace around inline `<em>`/`<strong>`/`<bdi>` tags!). Verify **100% of reconstructed narrative paragraphs** appear verbatim inside the exploded AZW3 container.

---

## 4. Searchable Vector-Text PDF (`book_hebrew.pdf`) via Typst

Why **Typst (`typst 0.15+`)** beats WeasyPrint and Chromium/Skia for RTL Hebrew + niqqud PDFs:
- **Chromium/Skia PDF** outputs reversed word order when extracted with `PyMuPDF`.
- **WeasyPrint (`Pango/Cairo`)** has a `ToUnicode` glyph-mapping bug on `שָׂ` (inserting spurious `“` into the text stream).
- **Typst + `Noto Serif Hebrew`** shapes Hebrew + niqqud (`GPOS` `mark`/`mkmk`) via HarfBuzz into crisp vector outlines (`Identity-H`), preserves **100% logical word order** on copy-paste and search, generates native PDF Bookmark Outlines (`doc.get_toc()`), and compiles a 350-page novel in **< 3 seconds**!

### Critical Typst Rules Used in `publishers.py`:
1. **`#set smartquote(enabled: false)`**: Prevents Typst from converting straight `"` and `'` into curly quotes in Hebrew acronyms (`בע"מ`, `קס"מ`), palatalized names (`ג'יני`, `קווידיץ'`), and dialogue, preserving exact searchability.
2. **Context-Aware Running Headers via `query(heading.where(level: 1))`**:
   - Never use mutable `state(...)` updates inside page body to suppress running headers on chapter-opening pages (`header: context` runs *before* body state updates on that page!).
   - Instead, query `query(heading.where(level: 1)).filter(h => h.location().page() == here().page())`: if non-empty, suppress the top running header and show a subtle centered bottom page number; otherwise, render Israeli-style alternating headers (`even`: `<page> / <Book Title>` right-aligned; `odd`: `<Chapter Title> / <page>` left-aligned).
3. **Continuous PDF Page Numbering**: Keep PDF page numbering continuous from page 1 (rather than resetting `#counter(page).update(1)` after front matter) so every page number printed in `סדר הפרקים` matches the PDF viewer's page box 1-for-1.
