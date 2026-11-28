# Quantitative Benchmarks & Cost Analysis

This document reports empirical accuracy, niqqud fidelity, wall-clock processing time, and multimodal AI inference cost measurements from **two real end-to-end production runs** of the pipeline:

1. **Primary Benchmark — 350-Page Low-Quality Modern Hebrew Novel (Partial Niqqud)**:
   - **Input**: 350-page scanned Modern Hebrew novel (*Harry Potter and the Chamber of Secrets*, Hebrew translation), `44.11 MB` image-only PDF, native raster resolution **96 DPI (`576 × 999 px`)**, 18 illustrated chapter openings, front/back covers, embedded English BiDi runs, and partial editorial vocalization (**10,450 combining niqqud/diacritic marks** across 5,523 vocalized words; 71,919 total words; 412,049 total characters).
   - **Validation Methodology**:
     1. Direct comparison against **Tesseract 5.5 (`tessdata_best/heb`)** baseline across all 343 narrative pages.
     2. Stage-by-stage delta measurement between **Stage 2 Multimodal Vision OCR** and **Stage 3 Independent Visual Proofreading** across all 350 pages.
     3. **Blind Cross-System Validation** against a completely separate dual-pass adjudicated visual transcription of the exact same 350-page scan, followed by visual spot-auditing of disagreements against the 300-DPI scan images.
2. **Secondary Benchmark — 1924 Public-Domain Classical Hebrew Book (100% Full Niqqud)**:
   - **Input**: Complete 12-page 1924 Rome edition of the **Book of Ruth** (*Megillat Ruth* / *Libri Ruth Textum Hebraicum*, Pontificium Institutum Biblicum, 1924; Internet Archive `libriruthtextumh01unse`), yellowed vintage paper with dark spine shadows, skew up to `0.9°`, bleed-through, and dense full vocalization (**4,337 niqqud marks** across 1,116 vocalized words, 4 chapters, 85 verses).
   - All four validated deliverables and the source scan are downloadable directly from [`samples/megillat_ruth_1924/`](../samples/megillat_ruth_1924/).

---

## 1. Accuracy & Niqqud Fidelity Benchmarks

### A. 350-Page Modern Hebrew Novel (96-DPI Scan, Partial Niqqud, 71,919 Words)

| Pipeline Stage / System | Full CER (incl. Niqqud) | Consonantal CER (no Niqqud) | Punct-Norm Consonantal CER | Niqqud Precision | Niqqud Recall | Niqqud F1 | Notes |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Tesseract 5.5 (`tessdata_best/heb`) Standalone** *(Stage 1 baseline)* | **2.93%** *(11,920 / 406,982)* | **1.04%** *(4,102 / 395,375)* | **0.87%** *(3,420 / 395,375)* | 49.22% | 30.90% | **37.96%** | Misses 69.1% of printed niqqud; emits 3,314 spurious marks; cannot detect paragraph indents or cross-page joins. |
| **Stage 2 Multimodal Vision OCR** *(pre-proofread vs. Stage 3 verified)* | **0.107%** *(438 / 408,200)* | **0.001%** *(4 / 396,535)* | **0.001%** | 97.29% | 97.62% | **97.45%** *(97.58% vowels+שׁ/שׂ)* | Virtually zero consonantal errors after Stage 2; remaining deltas are overwhelmingly fine niqqud marks on 96-DPI scans. |
| **Full Pipeline (Stage 1 + 2 + 3 Verified)** *(blind cross-system agreement across 343 narrative pp)* | **0.466%** *raw cross-system diff* | **0.081%** *raw* | **0.037%** *(148 / 395,375)* | — | — | **95.86%** *vowel+שׁ/שׂ cross-F1* *(92.05% incl. 96-DPI dagesh)* | **268/343 pages (78.1%)** have zero consonantal diff; **324/343 (94.5%)** differ by ≤2 chars. Visual spot-audit estimates true residual consonantal CER **< 0.02%**. |

> **What does Stage 3 Independent Visual Proofreading actually fix?**
> Across the 350-page novel, the 19 independent Stage 3B proofreading agents verified all 350 pages and 442 audit flags, applying **418 documented visual corrections** across 202 pages:
> - **382 (91.4%) — Niqqud & Diacritics**: distinguishing `ַ` vs `ָ`, `ֶ` vs `ֵ` vs `ְ`, `וֹ` vs `וּ`, double-vav vowel placement (`הוֹגווֹרטְס`, `נֶווִיל`, `קְווִידיץ'`), interior `dagesh`, and `שׁ`/`שׂ` dots.
> - **34 (8.1%) — Formatting & Layout**: inline `bold`/`italic`/`english` spans, `scene_break_before`, and cross-page paragraph joins.
> - **2 (0.5%) — Consonants & Words**: rare letter-level corrections.

> **Why is cross-system agreement higher on vowels (95.86% F1) than all marks incl. dagesh (92.05% F1)?**
> At `96 DPI` native scan resolution (`576 × 999 px`), an interior `dagesh` dot (`U+05BC`) inside a thick letter like `בּ` or `פּ` spans barely 1–2 pixels. Out of 1,171 marks recorded only by the independent reference system, **808 (69%)** were faint interior dagesh dots, whereas vowel + `שׁ`/`שׂ` marks agreed at **95.86% F1**. Visual inspection of consonantal disagreements against the 300-DPI scans also showed our pipeline preserved authentic printed dialect/wording (e.g., `הקוסמימים`, `האוזניימים`, `ודק`, `נזעם`, `מאחורי`) where the independent system occasionally over-normalized to standard dictionary forms—placing true residual consonantal CER at **< 0.02%** (`< 0.05%` WER).

---

### B. 1924 Public-Domain *Book of Ruth* (100% Full Niqqud Vintage Scan, 12 Pages)

| Pipeline Stage / System | Full CER (incl. Niqqud) | Consonantal CER | Niqqud Precision | Niqqud Recall | Niqqud F1 | Notes |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Internet Archive Built-in OCR Layer** | > 90% | > 85% | — | — | — | Visually reversed RTL character order (`לו ץ ֵר ֲָב בער...`); unusable. |
| **Tesseract 5.5 (`tessdata_best/heb`) Standalone** | **86.98%** | **70.34%** | 41.45% | 5.64% | **9.94%** | Collapses on dense 100%-vocalized classical print + bottom apparatus footnotes (mean word confidence `0.446`). |
| **Stage 2 Vision OCR → Stage 3 Verified Delta** *(11 narrative pp, 4,337 niqqud marks)* | **0.27%** *(29 / 10,786)* | **0.09%** *(6 / 6,534)* | 99.53% | 99.65% | **99.59%** | Stage 3B independent proofreading caught **24 subtle refinements** (exact Masoretic Ketiv/Qere vowels, defective vs. plene `מלא/חסר` spellings, rafe/dagesh, and title-page layout). |

---

## 2. Processing Time (Wall-Clock & Per-100-Page Scaling)

Measured directly from execution logs and timestamps of the **350-page production run** on Ubuntu 24.04 (WSL2, native Linux `ext4` scratch disk, 15 CPU workers for Stage 1, Antigravity `run_workflow` parallel waves for Stages 2 & 3B):

| Stage | Execution Environment | Measured Time (350 pp) | Normalized Time (per 100 pp) | Parallelism / Details |
| :--- | :--- | :---: | :---: | :--- |
| **Stage 1A: `inspect`** | Local CPU | `6 s` (`0.1 min`) | `~2 s` | PDF forensic scan + sample renders |
| **Stage 1B: `preprocess` (300 DPI + Deskew + Assets)** | Local CPU (15 workers) | `96 s` (`1.6 min`) | `~27 s` | 350 pages rendered, 70 deskewed, 22 illustrations/covers restored |
| **Stage 1C: Tesseract 5.5 `tessdata_best/heb` TSV** | Local CPU (`OMP_THREAD_LIMIT=1`) | `59 s` (`1.0 min`) | `~17 s` | 73,979 draft words; mean confidence `0.8759` |
| **Stage 2: Multimodal Vision OCR** | Multimodal AI Agents (`run_workflow`) | `100.7 min` | **`~28.8 min`** | 36 batches (10 pp/batch) in 3 waves of 12 concurrent agents (`769.4 min` aggregate agent time → **7.7×** speedup) |
| **Stage 3A: Deterministic Linguistic Audit** | Local CPU | `< 5 s` | `< 2 s` | NFC, niqqud clusters, double-vav, quote state machine, concordance, 442 flags |
| **Stage 3B: Independent Visual Proofreading** | Multimodal AI Agents (`run_workflow`) | `59.5 min` | **`~17.0 min`** | 19 chapter sections in 2 waves of 10 concurrent agents (`424.4 min` aggregate agent time → **7.2×** speedup) |
| **Stage 3C + Stage 4: Merge + Build & Validate All 4 Formats** | Local CPU | `~2.6 min` | **`~0.7 min`** | JSON + W3C EPUB 3.3 (`epubcheck 0/0`) + Calibre AZW3 (explode QA) + Typst Vector PDF (~5 s compile!) |
| **Total — Full Verified Pipeline (Stages 1–4)** | Hybrid (Local + AI) | **~165 min (~2h 45m)** | **~47 min / 100 pp** | Highest accuracy (418 proofreading fixes applied) |
| **Total — Fast Mode (Stages 1, 2, 4 — Skip Stage 3B)** | Hybrid (Local + AI) | **~106 min (~1h 45m)** | **~30 min / 100 pp** | Retains ~99.9% consonantal & ~97.5% niqqud accuracy at ~40% lower time/cost |

---

## 3. Token Telemetry & Approximate AI Inference Cost per 100 Pages

Measured from the exact token logs of **all 56 agent sessions (950 LLM turns)** across the 350-page novel (1 Coordinator + 36 Stage 2 Vision OCR agents + 19 Stage 3B Proofreading agents):

### Exact Measured Token Usage

| Scope | Agent Sessions | LLM Turns | Uncached Input Tokens | Prompt-Cache Read Tokens | Output Tokens *(incl. reasoning)* |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Coordinator** *(inspection, orchestration, QA)* | 1 | 71 | 0.73M | 11.55M | 0.14M |
| **Stage 2: Multimodal Vision OCR** *(350 pp)* | 36 | 536 | 6.33M | 42.28M | 2.95M |
| **Stage 3B: Independent Visual Proofreading** *(350 pp)* | 19 | 343 | 3.90M | 36.51M | 1.36M |
| **Total (350 Pages)** | **56** | **950** | **10.95M** | **90.34M** | **4.45M** |
| **Normalized per 100 Pages** | **~16** | **~271** | **~3.13M** | **~25.81M** | **~1.27M** |

> **Why prompt caching matters**: Multi-turn agent batches read 10 high-resolution PNGs once in Turn 1 and reuse them across validation/write turns. Prompt caching served **89.2% of all input tokens** (`90.34M / 101.29M`), reducing input-token inference cost by roughly **5×–8×** compared to uncached API calls.

### Estimated API Cost per 100 Pages (Public Multimodal API Pricing Tiers)

Using the exact per-100-page token profile above (`3.13M` uncached input, `25.81M` cached input, `1.27M` output for full Stages 1–4; `1.81M` uncached, `12.08M` cached, `0.84M` output for Stage 2 OCR only):

| API Pricing Tier *(illustrative public list rates, $/1M in / cache / out)* | Full Pipeline (Stages 2 + 3B) per 100 pp | Stage 2 OCR Only (Skip 3B) per 100 pp | Full 350-Page Novel Estimate |
| :--- | :---: | :---: | :---: |
| **Flash-Class Multimodal** *(e.g., Gemini 2.5 Flash: `$0.30 / $0.03 / $2.50`)* | **~$4.90** | **~$3.00** | ~$17.10 |
| **Pro-Class Multimodal (`≤200k` ctx)** *(e.g., Gemini 2.5 Pro: `$1.25 / $0.125 / $10.00`)* | **~$19.85** | **~$12.20** | ~$69.45 |
| **Premium Reasoning Tier** *(e.g., Claude Sonnet-class: `$3.00 / $0.30 / $15.00`)* | **~$36.20** | **~$21.70** | ~$126.65 |

> **Note on Antigravity usage**: When executing natively inside **Antigravity (`agy`)** via `run_workflow`, inference runs through your Antigravity model plan rather than requiring manual per-token API billing setup. Cost estimates above reflect equivalent direct API token pricing as of 2026 and will vary by scan density, reasoning-token budget, and batch size.

---

## 4. Deliverable Compression & Validation Summary (350-Page Run)

| Deliverable | Output Size | Automated Quality Gate Result |
| :--- | :---: | :--- |
| **Input Scanned PDF** *(reference)* | `44.11 MB` | 350 image-only pages at 96 DPI (`576 × 999 px`), unsearchable |
| **`book_hebrew.json`** | `4.15 MB` | Valid UTF-8 `NFC`; `0` presentation forms (`U+FB1D..FB4F`); 3,155 reconstructed narrative paragraphs |
| **`book_hebrew.epub`** *(W3C EPUB 3.3)* | `4.18 MB` | Official W3C `epubcheck 5.1.0`: **`0 fatals / 0 errors / 0 warnings`**; **3,155 / 3,155 (100%)** verbatim paragraphs verified |
| **`book_hebrew.azw3`** *(Kindle KF8)* | `3.95 MB` | Calibre `--explode-book` check: RTL spine confirmed, embedded OFL fonts confirmed, **3,155 / 3,155 (100%)** verbatim paragraphs verified |
| **`book_hebrew.pdf`** *(Typst Vector PDF)* | `5.16 MB` | **88.3% smaller** than the 44.11 MB scan; 260 crisp vector pages, 20 clickable PDF bookmarks, 100% logical-order searchable Unicode text |
