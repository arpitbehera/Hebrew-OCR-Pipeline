# Public-Domain Sample Outputs: *Megillat Ruth* (Rome, 1924)

This directory contains **complete, downloadable, machine-validated sample outputs in all four supported formats** produced end-to-end by this exact pipeline (`inspect` → `preprocess --flatten-illumination` → Stage 2 Multimodal Vision OCR → `prepare-proofread` → Stage 3B Independent Visual Proofreading → `merge-proofread` → `build-all`).

---

## Source Provenance & Public-Domain Status

- **Work**: *The Book of Ruth* (*מְגִלַּת רוּת* / *Libri Ruth Textum Hebraicum*), complete 4 chapters (85 verses).
- **Edition**: *Pontificium Institutum Biblicum*, edited by P. Paulus Joüon, S.I., Rome, **1924**.
- **Archive Source**: Internet Archive item [`libriruthtextumh01unse`](https://archive.org/details/libriruthtextumh01unse) (published 1924 — **Public Domain** worldwide).
- **Input PDF (`source_scan_1924.pdf`)**: 12-page RTL-ordered extract containing the 1924 title page (page 1) and all 11 Hebrew text pages covering Chapters 1–4 (pages 2–12). The vintage scan features yellowed aged paper, uneven gutter shadows, skew up to `0.9°`, reverse-side bleed-through, MRC dual-XObject layers, and dense full Masoretic vocalization (**4,337 niqqud combining marks** across 1,116 vocalized words).
- **Editorial Scope**: All Hebrew biblical verses are transcribed verbatim from the 1924 scan with full niqqud (including exact printed Masoretic *Ketiv/Qere* vowel combinations, defective/plene `מלא/חסר` spellings, `dagesh`, `rafe`, `שׁ`/`שׂ`, and `maqaf` `־`); bottom-of-page Latin/Greek critical apparatus footnotes are excluded from the Hebrew reading edition.

---

## Downloadable Sample Files

| File | Format | Size | Automated Verification |
| :--- | :--- | :---: | :--- |
| **[`book_hebrew.json`](book_hebrew.json)** | Structured UTF-8 `NFC` JSON | `116 KB` | 12 PDF pages, 4 chapters, 85 reconstructed verses, 4,337 niqqud marks, `0` presentation forms |
| **[`book_hebrew.epub`](book_hebrew.epub)** | Reflowable RTL **W3C EPUB 3.3** | `2.0 MB` | Official W3C `epubcheck 5.1.0`: **`0 fatals / 0 errors / 0 warnings`**; **85/85 (100%)** verbatim verses |
| **[`book_hebrew.azw3`](book_hebrew.azw3)** | Reflowable RTL **Kindle KF8** | `2.2 MB` | Exploded KF8 verification: RTL spine, embedded SIL OFL fonts, **85/85 (100%)** verbatim verses |
| **[`book_hebrew.pdf`](book_hebrew.pdf)** | Searchable RTL **Vector PDF** (Typst) | `1.1 MB` | 10 crisp vector pages, 5 PDF bookmarks, HarfBuzz `GPOS` `mark`/`mkmk` shaping, 16,254 searchable chars |
| **[`source_scan_1924.pdf`](source_scan_1924.pdf)** | Raw 1924 Scanned PDF Input | `521 KB` | Original 12-page vintage public-domain scan (try reproducing Stage 1 locally!) |
| **[`book_config.json`](book_config.json)** | Pipeline Configuration | `1.1 KB` | Exact config passed to `pipeline.cli preprocess` and `pipeline.cli build-all` |

---

## Reproduce Stage 1 Locally on This Sample

After installing the rootless toolchain (`bash ./scripts/bootstrap_toolchain.sh ~/.cache/hebrew-ocr-toolchain`), you can run Stage 1 restoration and baseline OCR directly on the included 1924 scan:

```bash
TOOLCHAIN="$HOME/.cache/hebrew-ocr-toolchain"
WORK_DIR="/tmp/ruth_demo"

PYTHONPATH=. "$TOOLCHAIN/.venv/bin/python" -m pipeline.cli preprocess \
  --pdf samples/megillat_ruth_1924/source_scan_1924.pdf \
  --config samples/megillat_ruth_1924/book_config.json \
  --work-dir "$WORK_DIR" \
  --toolchain "$TOOLCHAIN" \
  --dpi 300 \
  --flatten-illumination
```

Inspect `$WORK_DIR/pages_preprocessed/page_002.png` to see the illumination-flattened, niqqud-safe restoration compared against the raw 1924 scan, and compare `$WORK_DIR/tesseract_baseline/page_002.json` (Tesseract 5.5 alone: `86.98%` full CER / `9.94%` niqqud F1 on dense vocalized print) against the verified output in [`book_hebrew.json`](book_hebrew.json).
