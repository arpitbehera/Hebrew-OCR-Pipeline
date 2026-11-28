# AI Agent Execution Playbook

This playbook defines the exact turn-by-turn execution protocol for an autonomous AI agent (such as Antigravity) tasked with digitizing a scanned Hebrew PDF book into `book_hebrew.json`, `book_hebrew.epub`, `book_hebrew.azw3`, and `book_hebrew.pdf`.

---

## Golden Efficiency & Accuracy Principles

1. **Never Read External Editions**: Work strictly from the supplied PDF scan. If copyright pages, preliminary pages, or narrative pages are missing from the scan, report them in `quality_report.missing_pages` and set unavailable metadata fields (`isbn`, `publication_year`, `original_title`, etc.) to `null`.
2. **Use Local Linux Scratch for I/O**: On WSL2, reading/writing thousands of PNGs and JSONs on `/mnt/c/...` incurs severe DrvFs filesystem latency. Put `WORK_DIR` on native Linux ext4 (e.g., `<artifact_dir>/scratch/work` or `~/.cache/hebrew-ocr/<slug>`), and copy only the four final deliverables to the user's Windows target folder at the end.
3. **Never Poll Background Tasks**: When running `bootstrap_toolchain.sh`, `preprocess`, `vision_ocr_workflow.py`, or `proofread_workflow.py`, use reactive background wakeup—never poll in a loop or run shell `sleep`.
4. **Dual-Engine Synergy**:
   - **Tesseract 5.5 (`tessdata_best/heb`)** anchors word counts, line counts, and word-level OCR confidence scores (`0.0–1.0`), ensuring no line or paragraph is accidentally skipped.
   - **Multimodal Vision Agents** visually read every 300-DPI preprocessed PNG to reconstruct exact niqqud (`ניקוד`), dagesh (`ּ`), shin/sin dots (`שׁ`/`שׂ`), punctuation (`־` vs. `–`), italics/bold/diary/letter/poem formatting, and cross-page paragraph continuity (`continues_previous_paragraph` / `continues_on_next_page`), where Tesseract routinely errs.

---

## Step-by-Step Agent Protocol

### Phase 1: Toolchain Check & PDF Forensics (1–2 Turns)

1. Check if the shared toolchain already exists at `~/.cache/hebrew-ocr-toolchain` (or install it via `scripts/bootstrap_toolchain.sh` into `<scratch>/toolchain`).
2. Run `pipeline.cli inspect --pdf "<input.pdf>" --work-dir "$WORK_DIR"`.
3. Visually inspect the rendered sample pages in `$WORK_DIR/sample_pages/` (front matter, first 2 chapters, middle sample, last 5 pages) using `read_file` in parallel:
   - Identify front cover, half-title, series page, main title page, copyright/colophon page, dedication, table of contents (often at the **back** of Hebrew books!), chapter-opening layout, running header pattern (`even` vs. `odd` pages), illustration XObjects, and back cover.
   - Check scan quality: Are there dark spine/gutter shadows? Heavy skew? Faint niqqud? Two-up spread pages (2 book pages per PDF page)?
   - Populate `$WORK_DIR/book_config.json` from `schemas/book_config.example.json` with exact bibliographic strings (including niqqud as printed on the title page), front/end matter PDF page numbers, narrative PDF page range, printed-to-PDF page offset (if constant), and chapter illustration XObject mapping (auto-populated in `inspection_report.json` when chapters have dedicated XObjects!).

### Phase 2: Preprocessing & Baseline OCR (1 Turn)

Run `pipeline.cli preprocess`:
- Use `--dpi 300` for standard scans (`550–1200 px` wide rasters); use `--dpi 400` for very small print or dense vocalized poetry/prayer/children's books.
- Enable `--flatten-illumination` if `inspection_report.json` or visual inspection shows uneven lighting, gray backgrounds, or dark gutter shadows.
- Verify in console output:
  - Total pages processed == PDF page count.
  - `mean_ocr_confidence_overall` is numeric (not `null`/`nan` — typically `0.80–0.93` on Hebrew scans).
  - Review `near_duplicate_candidates` (if non-empty, visually inspect both page pairs to confirm whether the scanner duplicated a page).

### Phase 3: Full-Book Multimodal Vision OCR (`run_workflow`)

Invoke `run_workflow`:
```python
run_workflow(
    ScriptPath="/path/to/Hebrew-OCR-Pipeline/workflows/vision_ocr_workflow.py",
    Description="Full-book Hebrew Vision OCR across all batches",
    Args={"work_dir": WORK_DIR, "wave_size": 12},
)
```
- **Why `wave_size: 12` with `batch_size: 10`?**
  - Reading 10 PNGs in parallel in Turn 1 + reading `batch_XX_input.json` + writing `batch_XX.json` + validating takes each subagent only 3–4 turns without context-window fatigue.
  - Running 12 agents concurrently per wave avoids API rate-limit spikes; a 350-page book (36 batches) finishes in 3 clean waves.
  - Every batch output is cached on disk (`$WORK_DIR/vision_ocr/batch_XX.json`) and wrapped in a 3-attempt retry loop inside `vision_ocr_workflow.py`, so transient failures never abort the wave.

### Phase 4: Linguistic Audit & Independent Visual Proofreading

1. Run `pipeline.cli prepare-proofread --work-dir "$WORK_DIR"`.
2. Inspect `$WORK_DIR/audit_report.json`:
   - Check `missing_pdf_pages` (must be `[]`).
   - Check `pagination_issues`, `continuity_mismatches`, `tess_divergence_flags`, `suspicious_final_letters`, `double_vav_anomalies`, and `quote_anomalies`.
3. Launch the independent visual proofreading workflow across all sections (Front/End Matter + each Chapter):
   ```python
   run_workflow(
       ScriptPath="/path/to/Hebrew-OCR-Pipeline/workflows/proofread_workflow.py",
       Description="Independent section-by-section visual proofreading against 300-DPI scans",
       Args={"work_dir": WORK_DIR, "wave_size": 10},
   )
   ```
4. Run `pipeline.cli merge-proofread --work-dir "$WORK_DIR"` and verify `0` remaining boundary mismatches, `0` orphaned combining marks, and `0` presentation forms.

### Phase 5: Multi-Format Compilation & Visual QA Inspection

1. Run `pipeline.cli build-all --work-dir "$WORK_DIR" --config "$WORK_DIR/book_config.json" --toolchain "$TOOLCHAIN" --output-dir "<target_output_dir>"`.
2. Verify all automated checks exit `0`:
   - `book_hebrew.json`: Valid UTF-8 `NFC` JSON matching all page/chapter counts.
   - `book_hebrew.epub`: Official W3C `epubcheck` reports **`0 fatals / 0 errors / 0 warnings`** and **100% verbatim paragraph match**.
   - `book_hebrew.azw3`: Exploded KF8 container confirms `<spine page-progression-direction="rtl">`, embedded `.ttf` fonts, embedded images, and **100% verbatim paragraph match**.
   - `book_hebrew.pdf`: Typst compilation succeeds with embedded vector fonts, PDF bookmarks/TOC, logical-order searchable text, and rendered QA previews.
3. **Mandatory Visual QA**: Use `read_file` to inspect the rendered PNGs in `$WORK_DIR/qa_previews/` (cover, title page, TOC, Chapter 1 opening & body pages in **both** EPUB and PDF) to verify with your own eyes:
   - RTL text flow, right-margin paragraph indents, and English BiDi runs.
   - Zero niqqud clipping or mark collisions.
   - Centered decorative rules, clean illustration backgrounds, and accurate running headers.
4. Present clickable `file://` links to all deliverables and a concise processing report summarizing metrics from `$WORK_DIR/final_processing_report.json`.
