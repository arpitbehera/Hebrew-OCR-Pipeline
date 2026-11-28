# Hebrew OCR & Multi-Format Book Restoration Pipeline

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![EPUB 3.3](https://img.shields.io/badge/W3C_EPUBCheck_5.1-0_Errors_%2F_0_Warnings-brightgreen.svg)](docs/EBOOK_AND_PDF_PUBLISHING.md)
[![Formats](https://img.shields.io/badge/Outputs-JSON_%C2%B7_EPUB3_%C2%B7_AZW3_%C2%B7_Vector_PDF-informational.svg)](#downloadable-sample-outputs-public-domain)
[![RTL Hebrew + Niqqud](https://img.shields.io/badge/Hebrew_RTL-Full_%26_Partial_Niqqud_(NFC)-purple.svg)](docs/HEBREW_OCR_STANDARDS.md)

A production-grade, end-to-end pipeline for converting **low-quality scanned Hebrew book PDFs** (including partial or full **niqqud / ניקוד**, chapter illustrations, embedded English BiDi text, and special typography) into four publication-ready, machine-validated outputs:

1. **`book_hebrew.json`** — Complete, UTF-8 `NFC`-normalized structured transcription (`metadata`, `front_matter`, `chapters` with per-page & reconstructed cross-page paragraphs, `end_matter`, `quality_report`).
2. **`book_hebrew.epub`** — Reflowable RTL **W3C EPUB 3.3** e-book validated to **`0 errors / 0 warnings`** with official W3C `epubcheck 5.1+`, embedded SIL OFL Hebrew OpenType (`GPOS` `mark`/`mkmk`) fonts, responsive SVG covers, restored illustrations, and clickable TOC + landmarks.
3. **`book_hebrew.azw3`** — Reflowable RTL **Kindle Format 8 (KF8)** e-book converted via Calibre with embedded OFL fonts, native right-to-left page progression, cover thumbnail support, and 100% round-trip verified narrative text.
4. **`book_hebrew.pdf`** — Searchable, high-resolution **RTL vector-text PDF** compiled with **Typst + HarfBuzz**, featuring logical-order searchable Unicode text, PDF bookmark outlines, clickable dot-leader TOC, Israeli-style alternating running headers, and restored artwork.

---

## Visual Demo (Before → Stage 1 Restoration → After)

The same public-domain **1924 scanned page of the Book of Ruth (*Megillat Ruth*, Chapter 1)** before processing, after niqqud-safe Stage 1 restoration (`--flatten-illumination`), and after full-pipeline multi-format compilation:

![Before and after visual demo showing a 1924 scanned Hebrew page of the Book of Ruth transformed into a clean preprocessed scan and a searchable HarfBuzz vector PDF with full niqqud](assets/demo_before_after.png)

> **Why standard OCR fails on this page**: The original archive's built-in OCR layer produces reversed gibberish (`לו ץ ֵר ֲָב בער י ִהמ...`), and standalone **Tesseract 5.5 (`tessdata_best/heb`)** hits **86.98% CER / 9.94% niqqud F1** on the 1924 scan. Our hybrid pipeline recovers all **85 verses and 4,337 niqqud marks** into clean, searchable vector PDF and `0`-error EPUB 3.3 / AZW3 editions.

---

## Downloadable Sample Outputs (Public Domain)

Try the pipeline's actual end-to-end outputs on a complete public-domain classical Hebrew book — ***Megillat Ruth* (*Libri Ruth Textum Hebraicum*, Rome, 1924**, 4 chapters, 85 verses, 4,337 niqqud marks, sourced from Internet Archive [`libriruthtextumh01unse`](https://archive.org/details/libriruthtextumh01unse)):

| Deliverable | Format | Size | Automated Verification |
| :--- | :--- | :---: | :--- |
| **[`book_hebrew.json`](samples/megillat_ruth_1924/book_hebrew.json)** | Structured UTF-8 `NFC` JSON | `116 KB` | 12 PDF pages, 4 chapters, 85 verses, 4,337 niqqud marks, `0` presentation forms |
| **[`book_hebrew.epub`](samples/megillat_ruth_1924/book_hebrew.epub)** | Reflowable RTL **W3C EPUB 3.3** | `2.0 MB` | W3C `epubcheck 5.1.0`: **`0 fatals / 0 errors / 0 warnings`**; **85/85** verbatim |
| **[`book_hebrew.azw3`](samples/megillat_ruth_1924/book_hebrew.azw3)** | Reflowable RTL **Kindle KF8** | `2.2 MB` | Calibre explode QA: RTL spine, embedded OFL fonts, **85/85** verbatim |
| **[`book_hebrew.pdf`](samples/megillat_ruth_1924/book_hebrew.pdf)** | Searchable RTL **Vector PDF** | `1.1 MB` | 10 vector pages, 5 PDF bookmarks, HarfBuzz `GPOS` `mark`/`mkmk` shaping |
| **[`source_scan_1924.pdf`](samples/megillat_ruth_1924/source_scan_1924.pdf)** | Raw 1924 Scanned PDF Input | `521 KB` | Original vintage scan + [`book_config.json`](samples/megillat_ruth_1924/book_config.json) (reproduce Stage 1 locally!) |

See [`samples/megillat_ruth_1924/README.md`](samples/megillat_ruth_1924/README.md) for provenance and reproduction commands.

---

## Quantitative Benchmarks

Measured from our **full 350-page production benchmark** on a low-quality **96-DPI (`576 × 999 px`, 44.1 MB)** scanned Modern Hebrew novel (*Harry Potter and the Chamber of Secrets*, Hebrew translation: 350 pages, 18 chapters, 71,919 words, 412,049 characters, 10,450 combining niqqud marks) and cross-validated against an independent blind dual-pass transcription of the exact same scan, alongside our **1924 full-niqqud *Book of Ruth*** run. Full methodology and per-stage telemetry are in **[`docs/BENCHMARKS.md`](docs/BENCHMARKS.md)**.

### Accuracy & Niqqud Fidelity

| Dataset & Stage | Full CER (incl. Niqqud) | Consonantal CER | Niqqud F1 | Key Takeaway |
| :--- | :---: | :---: | :---: | :--- |
| **350-pp Modern Novel** — Tesseract 5.5 (`tessdata_best/heb`) alone | `2.93%` | `1.04%` (`0.87%` punct-norm) | **`37.96%`** *(30.9% recall)* | Drops 69.1% of printed niqqud; emits 3,314 spurious marks |
| **350-pp Modern Novel** — Stage 2 Vision OCR *(delta vs. Stage 3 verified)* | `0.107%` | `0.001%` *(4 / 396k chars)* | **`97.45%`** *(97.6% vowels+שׁ/שׂ)* | Stage 3B visual proofreading fixes 418 fine items (91.4% niqqud, 8.1% layout) |
| **350-pp Modern Novel** — **Full Verified Pipeline** *(blind cross-system check, 343 pp)* | `0.466%` *cross-diff* | **`0.037%`** *cross-diff* *(est. **< 0.02%** true CER)* | **`95.86%`** *vowel+שׁ/שׂ cross-F1* | **268/343 pages (78.1%)** identical; **324/343 (94.5%)** within ≤2 chars |
| **1924 *Book of Ruth*** *(100% full niqqud)* — Tesseract 5.5 alone | `86.98%` | `70.34%` | **`9.94%`** *(5.6% recall)* | Traditional OCR collapses on dense vintage vocalized print |
| **1924 *Book of Ruth*** *(100% full niqqud)* — **Stage 2 → Stage 3 Verified** | `0.27%` *delta* | `0.09%` *delta* | **`99.59%`** *pre-proofread* | Stage 3B resolved 24 Ketiv/Qere, `מלא/חסר`, and `rafe`/dagesh details |

### Processing Time & Approximate AI Inference Cost (per 100 Pages)

Derived directly from exact wall-clock timestamps and token logs across all **56 agent sessions / 950 LLM turns** of the 350-page production run (`~3.13M` uncached input + `~25.81M` prompt-cached input + `~1.27M` output tokens per 100 pages; 89.2% prompt-cache hit rate):

| Pipeline Profile | Wall-Clock Time / 100 pp | Flash-Class API *($0.30/$0.03/$2.50)* | Pro-Class API *($1.25/$0.125/$10.00)* | Premium Tier *($3.00/$0.30/$15.00)* |
| :--- | :---: | :---: | :---: | :---: |
| **Local Stages Only (Stage 1 + 3A + 3C + 4)** *(CPU only)* | **~1.5 min** | `$0.00` | `$0.00` | `$0.00` |
| **Fast Mode (Stages 1 + 2 + 4 — Skip Stage 3B Proofreading)** | **~30 min** *(12× wave parallel)* | **~$3.00** | **~$12.20** | **~$21.70** |
| **Full Verified Pipeline (Stages 1–4 incl. Stage 3B Proofreading)** | **~47 min** *(12× / 10× waves)* | **~$4.90** | **~$19.85** | **~$36.20** |

> On the 350-page novel (`44.11 MB` scan), the full verified pipeline finished in **~2h 45m wall-clock** (7.7× OCR parallelism, 7.2× proofreading parallelism) and produced a **5.16 MB** Typst vector PDF (**88.3% smaller** than the scan), **4.18 MB** W3C EPUB 3.3 (`0` errors/`0` warnings), **3.95 MB** Kindle AZW3, and **4.15 MB** UTF-8 JSON.

---

## AI Requirements & Antigravity Integration

This pipeline uses a **hybrid local + multimodal AI architecture** — **no local GPU is required**, and only Stages 2 and 3B invoke a multimodal vision LLM. See **[`docs/AI_REQUIREMENTS.md`](docs/AI_REQUIREMENTS.md)** for full details.

| Stage | Runs Locally (CPU, Free)? | Requires Multimodal Vision AI? | Purpose |
| :--- | :---: | :---: | :--- |
| **Stage 0–1**: `bootstrap_toolchain.sh`, `split-spreads`, `inspect`, `preprocess` | **Yes (100% local)** | No | Rootless toolchain install, 300–400 DPI restoration, illumination flattening, deskew, illustration extraction, and **Tesseract 5.5** (`tessdata_best/heb`) draft baseline |
| **Stage 2**: `workflows/vision_ocr_workflow.py` | No | **Yes (Required)** | Parallel vision agents read 300-DPI PNGs + Tesseract draft to reconstruct exact Hebrew text, niqqud, punctuation, typography, and cross-page joins |
| **Stage 3A & 3C**: `prepare-proofread`, `merge-proofread` | **Yes (100% local)** | No | Deterministic `NFC`/niqqud/double-vav/final-letter/quote/concordance audit & verified section merge |
| **Stage 3B**: `workflows/proofread_workflow.py` | No | **Yes (Recommended)** | Independent chapter vision agents verify every audit flag and full page directly against 300-DPI scans |
| **Stage 4**: `build-all` | **Yes (100% local)** | Optional visual QA | Generates & round-trip validates `JSON`, `EPUB 3.3` (`epubcheck`), `AZW3` (Calibre explode), and `Vector PDF` (Typst + HarfBuzz) |

- **Native Antigravity Integration**: [`workflows/vision_ocr_workflow.py`](workflows/vision_ocr_workflow.py) and [`workflows/proofread_workflow.py`](workflows/proofread_workflow.py) plug directly into **Antigravity (`run_workflow`)** with wave-bounded concurrency (`parallel()`), live `phase()` tracking, schema validation, disk-backed idempotent caching, and 3-attempt automatic retries.
- **Bring Your Own AI Harness / API**: Every Python CLI command (`pipeline/cli.py`) has **zero dependency on Antigravity**. You can run Stages 1, 3A, 3C, and 4 on any Linux/WSL2 machine and plug in any multimodal LLM or agent framework (Gemini API, Claude Code / Anthropic API, OpenAI API, LangGraph) using the standalone prompt templates in [`prompts/`](prompts/) and schemas in [`schemas/`](schemas/).

---

## Navigation Map (Start Here)

| Document / Path | Purpose |
| :--- | :--- |
| **[README.md](README.md)** | **Entry point**: visual demo, sample outputs, benchmarks, AI requirements, architecture, and quickstart |
| **[docs/BENCHMARKS.md](docs/BENCHMARKS.md)** | Full quantitative benchmarks: CER, niqqud F1, cross-system validation, stage timings, token telemetry & cost per 100 pages |
| **[docs/AI_REQUIREMENTS.md](docs/AI_REQUIREMENTS.md)** | Local CPU vs. Multimodal AI breakdown, model capabilities, native Antigravity integration, and BYO-harness guide |
| **[docs/AGENT_PLAYBOOK.md](docs/AGENT_PLAYBOOK.md)** | **Step-by-step execution runbook for AI agents** (`run_workflow`, batch sizing, QA gates) |
| **[docs/LOW_QUALITY_SCAN_RECOVERY.md](docs/LOW_QUALITY_SCAN_RECOVERY.md)** | Preprocessing strategies for low-DPI, skewed, shadowed, noisy, or MRC-layered scans |
| **[docs/HEBREW_OCR_STANDARDS.md](docs/HEBREW_OCR_STANDARDS.md)** | Canonical Hebrew Unicode (`NFC`), niqqud/dagesh/shin-sin rules, maqaf vs. dash, BiDi, partial vocalization |
| **[docs/EBOOK_AND_PDF_PUBLISHING.md](docs/EBOOK_AND_PDF_PUBLISHING.md)** | EPUB 3.3 `epubcheck` compliance, Kindle AZW3/KF8 quirks, Typst vector PDF, OpenType `GPOS` font preparation |
| **[samples/megillat_ruth_1924/](samples/megillat_ruth_1924/)** | Downloadable public-domain sample book in all 4 formats (`JSON`, `EPUB 3.3`, `AZW3`, `PDF`) + original 1924 scan |
| **[scripts/bootstrap_toolchain.sh](scripts/bootstrap_toolchain.sh)** | Rootless (no-`sudo`) installer for Python `.venv`, `tesseract 5.5+`, `tessdata_best`, `calibre`, `epubcheck`, `typst`, and OFL Hebrew fonts |
| **[pipeline/cli.py](pipeline/cli.py)** | Unified Python CLI (`split-spreads`, `inspect`, `preprocess`, `prepare-proofread`, `merge-proofread`, `build-all`) |
| **[workflows/](workflows/)** | Parameterized Antigravity `run_workflow` scripts for Stage 2 Vision OCR and Stage 3B Visual Proofreading |
| **[schemas/](schemas/)** & **[prompts/](prompts/)** | JSON Schemas, `book_config.example.json`, and standalone prompt templates for Vision OCR & Proofreading agents |
| **[LICENSE](LICENSE)** | MIT License |

---

## Pipeline Architecture

```
Low-Quality Scanned PDF
        │
        ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Stage 1: Inspect & Preprocess (`pipeline.cli inspect` / `preprocess`)   │  ← 100% Local CPU
│  • Copy PDF to fast local disk (avoids WSL /mnt/c random-seek bottleneck)│
│  • Analyze XObjects/SMasks; extract covers & isolated illustrations     │
│  • 300–400 DPI render → background illumination flattening (gutter      │
│    shadow removal) → projection-profile deskew → niqqud-safe contrast   │
│    stretch (γ=1.15, NO morphological erosion!) → unsharp mask           │
│  • 256-bit perceptual dhash duplicate-page detection                    │
│  • Single-thread-per-worker (`OMP_THREAD_LIMIT=1`) parallel Tesseract   │
│    5.5 `tessdata_best/heb` TSV baseline (word counts & confidences)     │
└─────────────────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Stage 2: Multimodal Vision OCR (`workflows/vision_ocr_workflow.py`)     │  ← Multimodal Vision AI
│  • Parallel waves of vision agents (~8–10 pages/batch)                  │
│  • Visually reads 300-DPI enhanced PNGs alongside Tesseract draft       │
│  • Reconstructs exact niqqud, shin/sin dots, dagesh, maqaf (`־`),       │
│    indentation, scene breaks, letters/poems/diaries, & page continuity  │
└─────────────────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Stage 3: Linguistic Audit & Independent Visual Proofreading             │  ← Local Audit + Vision AI
│  • `pipeline.cli prepare-proofread` (Local CPU):                        │
│    - Decomposes U+FB1D..FB4F presentation forms → canonical NFC         │
│    - Checks orphaned diacritics, multi-vowel clusters, double-vav       │
│      niqqud slips (`וִו`/`וֹו`), final/non-final letters, quote balance   │
│    - Diffs consonantal skeleton vs. Tesseract to catch skipped lines    │
│    - Builds book-wide vocalized concordance to flag rare niqqud typos   │
│  • `workflows/proofread_workflow.py` (Multimodal Vision AI):            │
│    - Fresh independent chapter agents verify every flag on the scans    │
│  • `pipeline.cli merge-proofread` (Local CPU) → `final_pages_verified`  │
└─────────────────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Stage 4: Multi-Format Compilation & Round-Trip QA (`build-all`)         │  ← 100% Local CPU
│  • `book_hebrew.json` → Schema, UTF-8 NFC, & pagination check           │
│  • `book_hebrew.epub` → Official W3C `epubcheck` (0 errors, 0 warnings) │
│  • `book_hebrew.azw3` → Calibre KF8 explode + 100% verbatim para check  │
│  • `book_hebrew.pdf`  → Typst vector PDF + TOC/search/render QA         │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Quickstart (End-to-End Run on a New Book)

### 0. One-Time Toolchain Bootstrap (Linux / WSL2, No `sudo` Required)

Installs Python `.venv` (`pymupdf`, `opencv-python-headless`, `pillow`, `numpy`, `lxml`, `beautifulsoup4`, `fonttools`, `typst`), `micromamba` (`tesseract`, `poppler`, `openjdk 21`, headless Qt6 shared libs), `tessdata_best` (`heb` + `eng`), standalone Calibre (`ebook-convert`, `calibre-debug`), W3C `epubcheck 5.1.0`, and static SIL OFL Hebrew/Latin fonts (`Noto Serif Hebrew`, `David Libre`, `Noto Serif` with verified `GPOS` `mark`/`mkmk` tables):

```bash
bash ./scripts/bootstrap_toolchain.sh ~/.cache/hebrew-ocr-toolchain
```

### 1. Inspect the Input PDF & Initialize `book_config.json`

Always place `--work-dir` on fast native Linux storage (e.g. `/tmp/ocr_job` or `~/.cache/ocr_jobs/<slug>`) rather than `/mnt/c` to avoid 50× WSL DrvFs I/O overhead:

```bash
PIPE_DIR="/path/to/Hebrew-OCR-Pipeline"
TOOLCHAIN="$HOME/.cache/hebrew-ocr-toolchain"
WORK_DIR="$HOME/.cache/ocr_jobs/my_book"

PYTHONPATH="$PIPE_DIR" "$TOOLCHAIN/.venv/bin/python" -m pipeline.cli inspect \
  --pdf "/path/to/scanned_hebrew_book.pdf" \
  --work-dir "$WORK_DIR"
```

Review `$WORK_DIR/inspection_report.json` (and sample PNGs in `$WORK_DIR/sample_pages/`), then copy and fill in `$WORK_DIR/book_config.json` from [`schemas/book_config.example.json`](schemas/book_config.example.json) using **only** bibliographic metadata visibly present in the book (`null` for unavailable fields).

### 2. Preprocess All Pages, Extract Illustrations & Run Baseline OCR

```bash
PYTHONPATH="$PIPE_DIR" "$TOOLCHAIN/.venv/bin/python" -m pipeline.cli preprocess \
  --pdf "/path/to/scanned_hebrew_book.pdf" \
  --config "$WORK_DIR/book_config.json" \
  --work-dir "$WORK_DIR" \
  --toolchain "$TOOLCHAIN" \
  --dpi 300 \
  --batch-size 10
```

> **Low-quality scan flag**: Add `--flatten-illumination` when pages have dark book-spine/gutter shadows, camera vignetting, or uneven gray paper backgrounds.

### 3. Run Full-Book Multimodal Vision OCR

- **In Antigravity**: Call `run_workflow` with `ScriptPath="/path/to/Hebrew-OCR-Pipeline/workflows/vision_ocr_workflow.py"` and `Args={"work_dir": "$WORK_DIR", "wave_size": 12}`.
- **In other agentic environments**: Fan out subagents over `$WORK_DIR/batch_inputs/batch_*_input.json` using [`prompts/vision_ocr_prompt.md`](prompts/vision_ocr_prompt.md).

### 4. Run Linguistic Audit & Independent Visual Proofreading

```bash
# Audit Vision OCR output & generate section-by-section proofreading packs
PYTHONPATH="$PIPE_DIR" "$TOOLCHAIN/.venv/bin/python" -m pipeline.cli prepare-proofread \
  --work-dir "$WORK_DIR" \
  --config "$WORK_DIR/book_config.json"
```

- Run `workflows/proofread_workflow.py` (`Args={"work_dir": "$WORK_DIR", "wave_size": 10}`) so independent proofreading agents verify every flagged niqqud variant, quote anomaly, cross-page continuation, and formatted block against the 300-DPI scan PNGs.
- Merge the verified sections into `$WORK_DIR/final_pages_verified.json`:

```bash
PYTHONPATH="$PIPE_DIR" "$TOOLCHAIN/.venv/bin/python" -m pipeline.cli merge-proofread \
  --work-dir "$WORK_DIR"
```

### 5. Build & Validate All 4 Deliverables (`JSON`, `EPUB`, `AZW3`, `PDF`)

```bash
PYTHONPATH="$PIPE_DIR" "$TOOLCHAIN/.venv/bin/python" -m pipeline.cli build-all \
  --work-dir "$WORK_DIR" \
  --config "$WORK_DIR/book_config.json" \
  --toolchain "$TOOLCHAIN" \
  --output-dir "/path/to/output_folder"
```

This generates `book_hebrew.json`, `book_hebrew.epub`, `book_hebrew.azw3`, and `book_hebrew.pdf`, runs **all automated round-trip validations** (`JSON` schema/NFC, `epubcheck 5.1.0`, exploded `AZW3` 100% verbatim paragraph check, and `PDF` vector font/bookmark/search check), writes QA preview PNGs to `$WORK_DIR/qa_previews/`, and outputs `$WORK_DIR/final_processing_report.json`.

---

## Core Non-Negotiable Quality Rules

1. **Zero Fabrication**: Never modernize מלא/חסר spelling, paraphrase, introduce niqqud where absent on the scan, or reconstruct missing pages/metadata from outside sources (`null` + explicit `quality_report.missing_pages`).
2. **Niqqud-Safe Image Processing**: Never run morphological erosion, median-blur denoising, or hard Otsu binarization on Hebrew scans—2–3 px niqqud dots (`ִ ְ ֶ ֵ ּ ׁ ׂ`) will vanish. Always use continuous-tone illumination flattening + gamma-adjusted contrast stretch.
3. **Single-Thread-Per-Worker Tesseract**: Always keep `OMP_THREAD_LIMIT=1` when running multi-process Tesseract; otherwise OpenMP thread oversubscription causes a 50–100× slowdown.
4. **Strict Round-Trip Validation**: Never deliver an `EPUB`, `AZW3`, or `PDF` without passing W3C `epubcheck` (`0 errors`), 100% verbatim paragraph round-trip extraction, and visual rendering inspection of rendered QA previews.

---

## License

This project is open source under the **[MIT License](LICENSE)**. Embedded sample fonts (`Noto Serif Hebrew`, `David Libre`, `Noto Serif`) are licensed under the **SIL Open Font License 1.1 (OFL-1.1)**, and the demonstration book in [`samples/megillat_ruth_1924/`](samples/megillat_ruth_1924/) is in the **Public Domain** (Rome, 1924).
