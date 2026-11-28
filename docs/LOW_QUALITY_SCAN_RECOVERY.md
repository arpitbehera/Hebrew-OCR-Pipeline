# Low-Quality Scan Recovery & Image Preprocessing Guide

Scanned Hebrew PDFs in the wild exhibit wide quality variation: low-resolution MRC foreground/background layers (`90–120 DPI`), skewed pages, curved spine/gutter shadows, yellowed/gray paper backgrounds, JPEG mosquito noise around tiny niqqud dots, and separate XObject illustrations overlaid on page rasters.

This document explains how [`pipeline/preprocess.py`](../pipeline/preprocess.py) handles each defect without damaging delicate Hebrew diacritics.

---

## 1. Why Standard OCR Preprocessing Destroys Hebrew Niqqud

In a typical `600 × 1000 px` book scan, a Hebrew `hiriq` (`ִ`), `shva` (`ְ`), `tsere` (`ֵ`), `dagesh` (`ּ`), or `shin/sin` dot (`שׁ`/`שׂ`) measures only **2 to 4 pixels** across, often rendered in mid-gray (`intensity 90–160`) due to anti-aliasing or JPEG compression.

| Common Naive Technique | Effect on Low-Quality Hebrew Scans | Pipeline Policy |
| :--- | :--- | :--- |
| **Otsu / Sauvola hard binarization** | Thresholds faint mid-gray niqqud dots to `255` (white), permanently erasing vocalization | **FORBIDDEN** |
| **Morphological opening/closing (`cv2.morphologyEx`)** | Treats 2–3 px dots as salt-and-pepper noise and erodes them away | **FORBIDDEN** |
| **3×3 or 5×5 median blur** | Obliterates 2 px dots and merges `tsere` (`..`) or `segol` (`∵`) into a single blob (`patah`!) | **FORBIDDEN** |
| **Deskewing every page (`|θ| < 0.25°`)** | Unnecessary resampling softens crisp pixel-aligned vertical/horizontal strokes | **Deskew ONLY when `|θ| ≥ 0.3°` using `INTER_LANCZOS4`** |

---

## 2. The Niqqud-Safe Restoration Pipeline

`pipeline/preprocess.py` executes the following continuous-tone restoration sequence per page:

### Step A: High-DPI Vector/Composite Rasterization (`300–400 DPI`)
- Renders the full PDF page via `pymupdf` (`page.get_pixmap(dpi=dpi, alpha=False)`), properly compositing any MRC `/SMask` layers and overlaid XObject graphics onto a ~`2100 × 3500 px` canvas (3.5–4× upsampling relative to legacy 95-DPI scans).

### Step B: Optional Background Illumination Flattening (`--flatten-illumination`)
- **When to enable**: Smartphone/camera scans, uneven flatbed lighting, dark spine/gutter shadows near the inner margin, or yellowed/stained paper.
- **How it works**: Estimates the slow-varying paper illumination field `B(x, y)` using a large-kernel morphological dilation + heavy Gaussian blur (`kernel ≈ 1/12 page width`), then divides `I_flat = clip(I / max(B, 1) * 255, 0, 255)`. Because `B(x, y)` only captures low-frequency lighting gradients, dark gutter shadows become uniform white while **every 2-pixel niqqud dot retains 100% of its local contrast**.

### Step C: Projection-Profile Deskew (`|θ| ≥ 0.3°`)
- Searches `[-3.0°, +3.0°]` in `0.1°` increments by maximizing the sum of squared first differences `∑ (P[y+1] - P[y])²` of horizontal ink projections across the central text block.
- Pages within `(-0.3°, +0.3°)` are left unrotated to preserve native sharpness; skewed pages are rotated with `cv2.INTER_LANCZOS4` and pure white border fill.

### Step D: Percentile Levels Stretch + Diacritic-Darkening Gamma + Unsharp Mask
- Maps the 1st-percentile ink core (`p_low ≤ 45`) to `0` and the 90th-percentile paper background (`p_high ≥ 225`) to `1.0`.
- Applies `stretched ** 1.15 * 255` (which pulls mid-gray anti-aliased niqqud dots darker toward black) followed by a subtle unsharp mask (`σ = 1.0, amount = 0.65`) and clips faint paper grain (`> 247 → 255`).
- Crops excess blank outer margins leaving a generous `60 px` white safety margin so running headers and page numbers remain intact for OCR verification.

---

## 3. Extracting & Restoring Covers and Chapter Illustrations

PDF book scans store illustrations in one of two ways:

1. **Dedicated XObjects (`drawn_xrefs` > 1 on chapter-opening pages)**:
   - `pipeline.cli inspect` scans all pages with `page.get_image_info(xrefs=True)` (which reports **actually drawn** XObjects and their bounding boxes, ignoring unused PDF `/Resources` entries).
   - `preprocess.py` extracts each dedicated illustration XObject directly from the PDF stream (`doc.extract_image(xref)`), upscales `2×` with `INTER_LANCZOS4`, normalizes the outer background to pure `255` white (`p92 → 255`) so there is never a gray rectangle around vignettes on e-readers, and applies gentle sharpening (`0.45`).
2. **Baked-In Illustrations (Single flat image per page)**:
   - When an illustration is baked into the same flat page image as the text, configure `"crop_illustrations"` in `book_config.json` with normalized `[x0, y0, x1, y1]` bounding boxes (`0.0–1.0` fractions of page width/height), and `preprocess.py` crops, auto-trims whitespace, upscales `2×`, and cleans the vignette seamlessly!

---

## 4. Handling Two-Up (Double-Page Spread) Scans

If a low-quality PDF contains **two printed pages side-by-side per PDF page** (landscape spread):
- In **RTL Hebrew books**, the **right half** of the spread is page `N` and the **left half** is page `N + 1`!
- Use `pipeline.cli split-spreads --pdf raw_spreads.pdf --out single_pages_rtl.pdf` (built into `pipeline/cli.py`) **before** `inspect`, which splits wide landscape spreads right-first, left-second into clean single-page sequence while keeping single-page covers intact.
