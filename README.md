# Hebrew OCR & Multi-Format Book Restoration Pipeline

A production-grade, end-to-end pipeline for converting **low-quality scanned Hebrew book PDFs** (including partial or full **niqqud / ניקוד**, chapter illustrations, embedded English BiDi text, and special typography) into four publication-ready, machine-validated outputs:

1. **`book_hebrew.json`** — Complete, UTF-8 `NFC`-normalized structured transcription (`metadata`, `front_matter`, `chapters` with per-page & reconstructed cross-page paragraphs, `end_matter`, `quality_report`).
2. **`book_hebrew.epub`** — Reflowable RTL **W3C EPUB 3.3** e-book validated to **`0 errors / 0 warnings`** with official W3C `epubcheck 5.1+`, embedded SIL OFL Hebrew OpenType (`GPOS` `mark`/`mkmk`) fonts, responsive SVG covers, restored illustrations, and clickable TOC + landmarks.
3. **`book_hebrew.azw3`** — Reflowable RTL **Kindle Format 8 (KF8)** e-book converted via Calibre with embedded OFL fonts, native right-to-left page progression, cover thumbnail support, and 100% round-trip verified narrative text.
4. **`book_hebrew.pdf`** — Searchable, high-resolution **RTL vector-text PDF** compiled with **Typst + HarfBuzz**, featuring logical-order searchable Unicode text, PDF bookmark outlines, clickable dot-leader TOC, Israeli-style alternating running headers, and restored artwork.

---

## Navigation Map (Start Here)

| Document / Path | Purpose |
| :--- | :--- |
| **[README.md](README.md)** | **Entry point**: architecture overview, quickstart, CLI reference, and directory layout |
| **[docs/AGENT_PLAYBOOK.md](docs/AGENT_PLAYBOOK.md)** | **Step-by-step execution runbook for AI agents** (`run_workflow`, batch sizing, QA gates) |
| **[docs/LOW_QUALITY_SCAN_RECOVERY.md](docs/LOW_QUALITY_SCAN_RECOVERY.md)** | Preprocessing strategies for low-DPI, skewed, shadowed, noisy, or MRC-layered scans |
| **[docs/HEBREW_OCR_STANDARDS.md](docs/HEBREW_OCR_STANDARDS.md)** | Canonical Hebrew Unicode (`NFC`), niqqud/dagesh/shin-sin rules, maqaf vs. dash, BiDi, partial vocalization |
| **[docs/EBOOK_AND_PDF_PUBLISHING.md](docs/EBOOK_AND_PDF_PUBLISHING.md)** | EPUB 3.3 `epubcheck` compliance, Kindle AZW3/KF8 quirks, Typst vector PDF, OpenType `GPOS` font preparation |
| **[scripts/bootstrap_toolchain.sh](scripts/bootstrap_toolchain.sh)** | Rootless (no-`sudo`) installer for Python `.venv`, `tesseract 5.5+`, `tessdata_best`, `calibre`, `epubcheck`, `typst`, and OFL Hebrew fonts |
| **[pipeline/cli.py](pipeline/cli.py)** | Unified Python CLI (`inspect`, `preprocess`, `audit`, `prepare-proofread`, `merge-proofread`, `build-all`, `validate`) |
| **[workflows/vision_ocr_workflow.py](workflows/vision_ocr_workflow.py)** | Parameterized parallel Multimodal Vision OCR workflow script |
| **[workflows/proofread_workflow.py](workflows/proofread_workflow.py)** | Parameterized parallel Independent Visual Proofreading workflow script |
| **[schemas/](schemas/)** | JSON Schemas and `book_config.example.json` configuration template |
| **[prompts/](prompts/)** | Standalone prompt templates for Vision OCR and Visual Proofreading agents |

---

## Pipeline Architecture

```
Low-Quality Scanned PDF
        │
        ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Stage 1: Inspect & Preprocess (`pipeline.cli inspect` / `preprocess`)   │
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
│ Stage 2: Multimodal Vision OCR (`workflows/vision_ocr_workflow.py`)     │
│  • Parallel waves of vision agents (~8–10 pages/batch)                  │
│  • Visually reads 300-DPI enhanced PNGs alongside Tesseract draft       │
│  • Reconstructs exact niqqud, shin/sin dots, dagesh, maqaf (`־`),       │
│    indentation, scene breaks, letters/poems/diaries, & page continuity  │
└─────────────────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Stage 3: Linguistic Audit & Independent Visual Proofreading             │
│  • `pipeline.cli audit` + `prepare-proofread`:                          │
│    - Decomposes U+FB1D..FB4F presentation forms → canonical NFC         │
│    - Checks orphaned diacritics, multi-vowel clusters, double-vav       │
│      niqqud slips (`וִו`/`וֹו`), final/non-final letters, quote balance   │
│    - Diffs consonantal skeleton vs. Tesseract to catch skipped lines    │
│    - Builds book-wide vocalized concordance to flag rare niqqud typos   │
│  • `workflows/proofread_workflow.py`:                                   │
│    - Fresh independent chapter agents verify every flag on the scans    │
│  • `pipeline.cli merge-proofread` → `final_pages_verified.json`         │
└─────────────────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────────────────┐
│ Stage 4: Multi-Format Compilation & Round-Trip QA (`build-all`)         │
│  • `book_hebrew.json` → Schema, UTF-8 NFC, & pagination check           │
│  • `book_hebrew.epub` → Official W3C `epubcheck` (0 errors, 0 warnings) │
│  • `book_hebrew.azw3` → Calibre KF8 explode + 100% verbatim para check  │
│  • `book_hebrew.pdf`  → Typst vector PDF + TOC/search/render QA         │
└─────────────────────────────────────────────────────────────────────────┘
```

### How the OCR Works

This pipeline uses a **dual-engine OCR strategy** rather than a single local model:

1. **Local Baseline Anchor (Tesseract — not an LLM)**: In Stage 1 (`pipeline/preprocess.py`), **Tesseract 5.5** (`tessdata_best/heb`)—a traditional, lightweight local LSTM-based OCR engine rather than an LLM—runs on preprocessed 300–400 DPI page PNGs to produce a fast draft transcription with word counts and confidence scores, anchoring the text so no lines are accidentally skipped.
2. **Primary Visual Transcription (Multimodal Vision LLM Agents)**: In Stage 2 (`workflows/vision_ocr_workflow.py`), parallel multimodal vision LLM agents (using your active agent model, e.g., Gemini) visually read every page image directly alongside the Tesseract draft to reconstruct the exact Hebrew text, niqqud (`ניקוד`), punctuation, formatting, and cross-page paragraph continuity.
3. **Deterministic Audit & Independent Visual Proofreading**: In Stage 3 (`pipeline/audit.py` + `workflows/proofread_workflow.py`), a deterministic Python linguistic audit flags remaining orthographic, diacritic, quote, and divergence anomalies, and dispatches a second wave of independent multimodal vision LLM agents to visually verify and correct every flag against the scan images.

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
  --work-dir "$WORK_DIR"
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
