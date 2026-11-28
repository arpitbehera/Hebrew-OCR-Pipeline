# AI Requirements & Antigravity Integration

This pipeline is intentionally designed as a **hybrid deterministic + multimodal AI architecture**. Every step that can be solved reliably and reproducibly on a local CPU runs **100% locally with zero API calls and zero GPU requirements**, while a **multimodal vision-capable AI agent** is invoked **only** where traditional OCR engines fail—reading low-DPI Hebrew scans with partial or full niqqud (`ניקוד`), reconstructing paragraph indentation/continuation, and visually proofreading anomalies against the original scan images.

---

## 1. Local vs. Multimodal AI Component Breakdown

| Stage | Module / Entry Point | Runs Locally (CPU)? | Requires Multimodal Vision AI? | What It Does |
| :--- | :--- | :---: | :---: | :--- |
| **Stage 0: Toolchain Setup** | [`scripts/bootstrap_toolchain.sh`](../scripts/bootstrap_toolchain.sh) | **Yes (100% local)** | No | Rootless install of Python `.venv`, Tesseract 5.5 (`tessdata_best/heb`), Calibre, W3C `epubcheck 5.1.0`, Typst, and static SIL OFL Hebrew fonts (`GPOS` `mark`/`mkmk`). |
| **Stage 1A: PDF Forensics** | `pipeline.cli split-spreads` / `inspect` | **Yes (100% local)** | Optional (visual review of sample PNGs) | Copies PDF to local ext4 scratch, splits RTL two-up spreads, inspects drawn XObjects/SMasks, detects chapter vignettes, and renders sample PNGs for configuring `book_config.json`. |
| **Stage 1B: Restoration & Baseline OCR** | `pipeline.cli preprocess` ([`pipeline/preprocess.py`](../pipeline/preprocess.py)) | **Yes (100% local)** | No | 300–400 DPI composite rendering, optional illumination flattening, projection-profile deskew, niqqud-safe gamma contrast stretch, illustration upscaling, 256-bit `dhash` duplicate detection, and multi-process single-thread-per-worker (`OMP_THREAD_LIMIT=1`) **Tesseract 5.5** (`tessdata_best/heb`) TSV draft baseline. |
| **Stage 2: Primary Visual OCR** | [`workflows/vision_ocr_workflow.py`](../workflows/vision_ocr_workflow.py) / [`prompts/vision_ocr_prompt.md`](../prompts/vision_ocr_prompt.md) | No | **Yes (Required)** | Parallel waves of multimodal vision agents read 300-DPI preprocessed PNGs alongside the Tesseract draft to transcribe exact Hebrew text, niqqud, dagesh, shin/sin dots, maqaf (`־`), typography (`italic`, `bold`, `letter`, `poem`, `english` BiDi), and cross-page continuity. |
| **Stage 3A: Linguistic Audit** | `pipeline.cli prepare-proofread` ([`pipeline/audit.py`](../pipeline/audit.py)) | **Yes (100% local)** | No | Deterministic Unicode `NFC` + `U+FB1D..FB4F` decomposition, orphaned/multi-vowel niqqud checks, double-vav vowel-order checks, final/non-final consonant checks, dialogue quote state machine, Tesseract consonantal divergence diffing, and book-wide vocalized concordance building. |
| **Stage 3B: Independent Visual Proofreading** | [`workflows/proofread_workflow.py`](../workflows/proofread_workflow.py) / [`prompts/proofread_prompt.md`](../prompts/proofread_prompt.md) | No | **Yes (Strongly Recommended)** | Fresh, independent chapter-level vision agents inspect every flagged anomaly and perform a full-page sweep against the 300-DPI scans, eliminating >90% of residual niqqud and layout slips without inventing absent marks. |
| **Stage 3C: Verified Merge** | `pipeline.cli merge-proofread` | **Yes (100% local)** | No | Merges verified section outputs into `final_pages_verified.json`, reconciles page-boundary continuity flags, and re-enforces canonical `NFC`. |
| **Stage 4: Multi-Format Compilation & QA** | `pipeline.cli build-all` ([`pipeline/publishers.py`](../pipeline/publishers.py)) | **Yes (100% local)** | Optional (visual QA of rendered previews) | Builds and round-trip validates `book_hebrew.json`, W3C EPUB 3.3 (`epubcheck 0 errors / 0 warnings`), Kindle `AZW3` (exploded 100% verbatim check), and searchable RTL Typst vector PDF, rendering QA preview PNGs to `$WORK_DIR/qa_previews/`. |

> **Key takeaway**: No local GPU is required anywhere in the pipeline. All local stages (`Stage 0`, `Stage 1`, `Stage 3A`, `Stage 3C`, `Stage 4`) run on standard Linux / WSL2 CPUs in **~3–5 minutes total for a 350-page book**.

---

## 2. Multimodal Model Capabilities Needed (Stages 2 & 3B)

To achieve publication-grade Hebrew OCR (<0.05% consonantal CER and >97% niqqud fidelity), the multimodal vision LLM driving Stages 2 and 3B should support:

1. **High-Resolution Image Input**: Must resolve 2–3 px Hebrew diacritics (`ִ ְ ֶ ֵ ַ ָ ּ ׁ ׂ`) on 300-DPI book scans (~`1700 × 2800 px` per page) without aggressively downscaling images below readable diacritic resolution.
2. **Multi-Image Batch Context**: Each Stage 2 OCR batch reads **8–10 page PNGs + 1 Tesseract draft JSON** in a single agent session (~`100k–160k` context tokens including image tiles and output JSON). Each Stage 3B proofreading section reads **1 chapter (~10–22 page PNGs) + audit flags**.
3. **Strong Hebrew & Unicode NFC Fidelity**: Must accurately distinguish visually confusable Hebrew letters (`ב`/`כ`, `ד`/`ר`/`ך`, `ה`/`ח`/`ת`, `ו`/`ז`/`י`/`ן`, `ס`/`ם`), preserve exact printed niqqud without hallucinating absent vocalization, and emit valid UTF-8 JSON.
4. **Tool / File Execution (for Agentic Workflows)**: The reference workflows (`workflows/*.py`) expect an agent capable of calling `read_file` on PNGs/JSONs, writing UTF-8 JSON to disk, and executing a short Python validation check.

In our 350-page production benchmark (see [`docs/BENCHMARKS.md`](BENCHMARKS.md)), a frontier **Gemini Pro-class multimodal reasoning model** orchestrated via Antigravity achieved **99.96% cross-system consonantal agreement** and **97.45% pre-proofread niqqud F1** (further refined with 418 visual fixes in Stage 3B). Lighter **Flash-class multimodal models** can be used for lower cost (~4× cheaper per 100 pages), though dense or severely degraded niqqud scans benefit noticeably from Pro-class vision reasoning—especially during Stage 3B proofreading.

---

## 3. Native Antigravity Integration

This repository ships with first-class **Google Antigravity (`agy`)** integration via the built-in `run_workflow` orchestration engine:

### How Antigravity Orchestrates the Pipeline

Both [`workflows/vision_ocr_workflow.py`](../workflows/vision_ocr_workflow.py) and [`workflows/proofread_workflow.py`](../workflows/proofread_workflow.py) use Antigravity's native workflow primitives:

- **`phase(...)`**: Reports live wave progress in the Antigravity UI (`Vision OCR Wave 1/3`, `Independent Proofreading Wave 1/2`).
- **`parallel(wave, fn)`**: Fans out concurrent subagents in bounded waves (`wave_size=12` for Stage 2 OCR; `wave_size=10` for Stage 3B proofreading), achieving **7.2–7.7× effective wall-clock speedup** without triggering API rate-limit bursts.
- **`agent(prompt=..., schema=RESULT_SCHEMA, type_name="self", workspace="inherit")`**: Spawns each batch/section in an isolated conversation context inheriting the workspace and model, enforcing structured JSON completion contracts.
- **Disk-Backed Idempotency & 3-Attempt Auto-Retry**: Before launching an agent, every batch/section checks whether `$WORK_DIR/vision_ocr/batch_XX.json` (or `proofread_results/section_XX_proofread.json`) already exists with the exact expected `pdf_page_number` list. Interrupted runs resume seamlessly from disk with zero wasted tokens, and transient errors retry up to 3 times automatically.

### Running End-to-End Inside Antigravity

Point Antigravity at this repository and follow [`docs/AGENT_PLAYBOOK.md`](AGENT_PLAYBOOK.md):

```python
# Stage 2: Full-Book Multimodal Vision OCR
run_workflow(
    ScriptPath="/path/to/Hebrew-OCR-Pipeline/workflows/vision_ocr_workflow.py",
    Description="Full-book Hebrew Vision OCR across all batches",
    Args={"work_dir": "/path/to/work_dir", "wave_size": 12},
)

# Stage 3B: Independent Section-by-Section Visual Proofreading
run_workflow(
    ScriptPath="/path/to/Hebrew-OCR-Pipeline/workflows/proofread_workflow.py",
    Description="Independent visual proofreading against 300-DPI scans",
    Args={"work_dir": "/path/to/work_dir", "wave_size": 10},
)
```

> **WSL2 Performance Note**: Always place `--work-dir` on native Linux `ext4` (e.g., `~/.cache/ocr_jobs/<slug>` or `<artifact_dir>/scratch/work`) rather than Windows DrvFs (`/mnt/c/...`), and never override `OMP_THREAD_LIMIT=1` when running Tesseract.

---

## 4. Running Without Antigravity (Bring Your Own AI Harness / API)

All core Python modules (`pipeline/cli.py`, `preprocess.py`, `audit.py`, `unicode_hebrew.py`, `publishers.py`) have **zero dependency on Antigravity**. You can run Stages 1, 3A, 3C, and 4 directly from any Linux/macOS/WSL2 terminal and plug in **any** multimodal AI harness or direct Vision API for Stages 2 and 3B:

1. **Run Stage 1 locally**:
   ```bash
   python -m pipeline.cli preprocess --pdf book.pdf --config "$WORK_DIR/book_config.json" \
     --work-dir "$WORK_DIR" --toolchain "$TOOLCHAIN" --dpi 300 --batch-size 10 --flatten-illumination
   ```
   This emits `$WORK_DIR/batch_inputs/batches_manifest.json` and per-batch `batch_XX_input.json` files containing preprocessed PNG paths and Tesseract baseline drafts.
2. **Execute Stage 2 with your preferred multimodal agent or Vision API** (e.g., Gemini API, Claude Code / Anthropic API, OpenAI API, or LangGraph):
   - Feed each `batch_XX_input.json` + its referenced 300-DPI PNGs using the standalone prompt template in [`prompts/vision_ocr_prompt.md`](../prompts/vision_ocr_prompt.md).
   - Save each output conforming to [`schemas/vision_batch.schema.json`](../schemas/vision_batch.schema.json) to `$WORK_DIR/vision_ocr/batch_XX.json`.
3. **Run Stage 3A locally**:
   ```bash
   python -m pipeline.cli prepare-proofread --work-dir "$WORK_DIR" --config "$WORK_DIR/book_config.json"
   ```
   This writes `$WORK_DIR/proofread_inputs/proofread_manifest.json` and `section_XX_input.json`.
4. **Execute Stage 3B with a fresh multimodal session** (no shared conversation context with Stage 2):
   - Feed each `section_XX_input.json` + its page PNGs using [`prompts/proofread_prompt.md`](../prompts/proofread_prompt.md).
   - Save outputs to `$WORK_DIR/proofread_results/section_XX_proofread.json`.
   *(If you choose to skip Stage 3B to save cost/time, you can copy `vision_pages_merged.json` directly to `final_pages_verified.json`—see [`docs/BENCHMARKS.md`](BENCHMARKS.md) for the exact accuracy vs. cost trade-off.)*
5. **Run Stages 3C & 4 locally**:
   ```bash
   python -m pipeline.cli merge-proofread --work-dir "$WORK_DIR"
   python -m pipeline.cli build-all --work-dir "$WORK_DIR" --config "$WORK_DIR/book_config.json" \
     --toolchain "$TOOLCHAIN" --output-dir ./results
   ```

---

## 5. System & Software Prerequisites

| Component | Requirement | Notes |
| :--- | :--- | :--- |
| **OS** | Linux or Windows WSL2 (Ubuntu 22.04/24.04 tested) | Native `ext4` scratch disk strongly recommended on WSL2 |
| **Privileges** | **No `sudo` / root required** | `scripts/bootstrap_toolchain.sh` installs everything under one user directory |
| **Hardware** | Multi-core CPU (8+ threads recommended), 4+ GB RAM, ~2 GB disk for toolchain | **No GPU required** |
| **Local Toolchain** | Python 3.11+, Tesseract 5.5 (`tessdata_best/heb`), Calibre 8+, OpenJDK 21 + W3C `epubcheck 5.1.0`, Typst 0.15+, SIL OFL Hebrew fonts | Installed automatically by `scripts/bootstrap_toolchain.sh` |
| **AI Access** | Antigravity (`run_workflow`) **or** any Vision-capable LLM API/harness | Only required for Stage 2 Vision OCR and Stage 3B Visual Proofreading |
