"""
Deep module for Stage 1:
- RTL two-up spread splitting
- PDF scan forensics & illustration XObject discovery (`inspect_pdf`)
- Niqqud-safe continuous-tone image restoration (optional illumination flattening,
  projection-profile deskew, diacritic-darkening contrast stretch, unsharp mask)
- 256-bit perceptual `dhash` duplicate detection
- Single-thread-per-worker (`OMP_THREAD_LIMIT=1`) parallel Tesseract 5.5 TSV baseline OCR
- Vision OCR batch input generation with adjacent-page boundary context
"""

from __future__ import annotations

import csv
import io
import json
import os
import shutil
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

os.environ["OMP_THREAD_LIMIT"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"

import cv2
import numpy as np
import pymupdf
from PIL import Image

cv2.setNumThreads(1)


def split_rtl_spreads(in_pdf: Path, out_pdf: Path, aspect_threshold: float = 1.15) -> dict:
    """
    Split landscape two-up Hebrew spreads into single pages in RTL order (right half first, left half second).
    Leaves portrait single pages (such as front/back covers) intact.
    """
    src = pymupdf.open(str(in_pdf))
    dst = pymupdf.open()
    spreads_split = 0
    for i, page in enumerate(src):
        r = page.rect
        if r.width / max(1.0, r.height) >= aspect_threshold:
            mid_x = r.x0 + r.width / 2.0
            right_rect = pymupdf.Rect(mid_x, r.y0, r.x1, r.y1)
            left_rect = pymupdf.Rect(r.x0, r.y0, mid_x, r.y1)
            for clip_r in (right_rect, left_rect):
                np_p = dst.new_page(width=clip_r.width, height=clip_r.height)
                np_p.show_pdf_page(np_p.rect, src, i, clip=clip_r)
            spreads_split += 1
        else:
            np_p = dst.new_page(width=r.width, height=r.height)
            np_p.show_pdf_page(np_p.rect, src, i)
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    dst.save(str(out_pdf))
    total_out = len(dst)
    dst.close()
    src.close()
    return {"input_pages": i + 1, "spreads_split": spreads_split, "output_pages": total_out, "output_pdf": str(out_pdf)}


def inspect_pdf(pdf_path: Path, work_dir: Path, sample_dpi: int = 220) -> dict:
    """Analyze PDF dimensions, text layers, drawn XObjects, and render sample pages."""
    work_dir.mkdir(parents=True, exist_ok=True)
    local_pdf = work_dir / "source_book.pdf"
    if not local_pdf.exists():
        shutil.copy2(pdf_path, local_pdf)

    doc = pymupdf.open(str(local_pdf))
    total = len(doc)
    size_counts: dict[str, int] = {}
    pages_with_text = 0
    multi_image_pages = []

    for idx, p in enumerate(doc):
        key = f"{round(p.rect.width, 1)}x{round(p.rect.height, 1)}"
        size_counts[key] = size_counts.get(key, 0) + 1
        if len(p.get_text("text").strip()) > 20:
            pages_with_text += 1
        drawn = p.get_image_info(xrefs=True)
        if len(drawn) > 1:
            multi_image_pages.append(
                {
                    "pdf_page": idx + 1,
                    "drawn_images": [
                        {
                            "xref": d["xref"],
                            "width": d["width"],
                            "height": d["height"],
                            "bbox": [round(x, 1) for x in d["bbox"]],
                        }
                        for d in drawn
                    ],
                }
            )

    # Render diagnostic sample pages
    sample_dir = work_dir / "sample_pages"
    sample_dir.mkdir(parents=True, exist_ok=True)
    sample_indices = sorted(
        set(
            [p for p in range(1, min(9, total + 1))]
            + ([total // 2] if total > 20 else [])
            + [p for p in range(max(1, total - 3), total + 1)]
        )
    )
    for pno in sample_indices:
        doc[pno - 1].get_pixmap(dpi=sample_dpi, alpha=False).save(str(sample_dir / f"page_{pno:03d}.png"))

    # Auto-propose chapter illustrations when pages have a small vignette XObject overlaid on a full-page scan
    proposed_ch_illustrations = {}
    ch_counter = 1
    for item in multi_image_pages:
        pno = item["pdf_page"]
        small_imgs = [im for im in item["drawn_images"] if im["width"] < 520 and im["height"] < 520 and im["xref"] > 0]
        if small_imgs and 2 <= pno <= total - 2:
            proposed_ch_illustrations[str(ch_counter)] = {
                "pdf_page": pno,
                "xref": small_imgs[-1]["xref"],
                "crop_box_norm": None,
            }
            ch_counter += 1

    doc.close()

    report = {
        "source_pdf": str(pdf_path),
        "local_cached_pdf": str(local_pdf),
        "total_pdf_pages": total,
        "pages_with_embedded_text_layer": pages_with_text,
        "page_dimensions_pts": size_counts,
        "multi_xobject_pages_count": len(multi_image_pages),
        "multi_xobject_pages": multi_image_pages,
        "sample_pages_rendered": sample_indices,
        "sample_pages_dir": str(sample_dir),
        "proposed_chapter_illustrations": proposed_ch_illustrations,
    }
    (work_dir / "inspection_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def enhance_illustration(img_pil: Image.Image, upscale: int = 2, clean_white_bg: bool = True) -> Image.Image:
    arr = np.array(img_pil.convert("RGB"))
    h, w = arr.shape[:2]
    if upscale > 1:
        arr = cv2.resize(arr, (w * upscale, h * upscale), interpolation=cv2.INTER_LANCZOS4)
    if clean_white_bg:
        gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY).astype(np.float32)
        p_high = max(235.0, float(np.percentile(gray, 92)))
        p_low = min(30.0, float(np.percentile(gray, 2)))
        norm = np.clip((gray - p_low) / max(1.0, (p_high - p_low)) * 255.0, 0, 255)
        blur = cv2.GaussianBlur(norm, (0, 0), 1.0)
        sharp = np.clip(norm + 0.45 * (norm - blur), 0, 255).astype(np.uint8)
        return Image.fromarray(sharp, mode="L")
    arr_f = arr.astype(np.float32)
    blur = cv2.GaussianBlur(arr_f, (0, 0), 0.9)
    sharp = np.clip(arr_f + 0.35 * (arr_f - blur), 0, 255).astype(np.uint8)
    return Image.fromarray(sharp, mode="RGB")


def _extract_or_crop_image(doc: pymupdf.Document, pdf_page: int, xref: int | None, crop_box_norm: list[float] | None) -> Image.Image:
    if xref:
        d = doc.extract_image(int(xref))
        return Image.open(io.BytesIO(d["image"]))
    page = doc[pdf_page - 1]
    if crop_box_norm:
        x0, y0, x1, y1 = crop_box_norm
        r = page.rect
        clip = pymupdf.Rect(
            r.x0 + x0 * r.width,
            r.y0 + y0 * r.height,
            r.x0 + x1 * r.width,
            r.y0 + y1 * r.height,
        )
        pix = page.get_pixmap(dpi=300, clip=clip, alpha=False)
    else:
        pix = page.get_pixmap(dpi=300, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    if crop_box_norm:
        gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        ys, xs = np.where(gray < 240)
        if len(ys) > 10:
            pad = 18
            arr = arr[
                max(0, int(ys.min()) - pad) : min(arr.shape[0], int(ys.max()) + pad),
                max(0, int(xs.min()) - pad) : min(arr.shape[1], int(xs.max()) + pad),
            ]
    return Image.fromarray(arr, mode="RGB")


def extract_book_assets(doc: pymupdf.Document, config: dict, assets_dir: Path) -> dict:
    assets_dir.mkdir(parents=True, exist_ok=True)
    layout = config.get("layout", {})
    manifest: dict = {"chapters": {}, "front_matter": {}}

    # Front cover
    fc_page = layout.get("front_cover_pdf_page")
    if fc_page:
        im = _extract_or_crop_image(doc, fc_page, layout.get("front_cover_xref"), None)
        enh = enhance_illustration(im, upscale=2, clean_white_bg=False)
        out = assets_dir / "cover_front.jpg"
        enh.save(out, quality=92, subsampling=0)
        manifest["cover_front"] = {"pdf_page": fc_page, "path": str(out), "size": list(enh.size)}

    # Back cover
    bc_page = layout.get("back_cover_pdf_page")
    if bc_page:
        im = _extract_or_crop_image(doc, bc_page, layout.get("back_cover_xref"), None)
        enh = enhance_illustration(im, upscale=2, clean_white_bg=False)
        out = assets_dir / "cover_back.jpg"
        enh.save(out, quality=92, subsampling=0)
        manifest["cover_back"] = {"pdf_page": bc_page, "path": str(out), "size": list(enh.size)}

    # Front-matter illustrations
    for fm_ill in layout.get("front_matter_illustrations", []):
        ill_id = fm_ill["id"]
        im = _extract_or_crop_image(doc, fm_ill["pdf_page"], fm_ill.get("xref"), fm_ill.get("crop_box_norm"))
        enh = enhance_illustration(im, upscale=2, clean_white_bg=True)
        out = assets_dir / f"{ill_id}.png"
        enh.save(out)
        manifest["front_matter"][ill_id] = {"pdf_page": fm_ill["pdf_page"], "path": str(out), "size": list(enh.size)}

    # Chapter illustrations
    for ch_key, spec in sorted(layout.get("chapter_illustrations", {}).items(), key=lambda kv: int(kv[0])):
        ch_num = int(ch_key)
        im = _extract_or_crop_image(doc, spec["pdf_page"], spec.get("xref"), spec.get("crop_box_norm"))
        orig_sz = list(im.size)
        enh = enhance_illustration(im, upscale=2, clean_white_bg=True)
        out = assets_dir / f"chapter_{ch_num:02d}.png"
        enh.save(out)
        manifest["chapters"][str(ch_num)] = {
            "chapter_number": ch_num,
            "pdf_page": spec["pdf_page"],
            "orig_size": orig_sz,
            "enhanced_size": list(enh.size),
            "path": str(out),
        }

    (assets_dir / "assets_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def flatten_page_illumination(gray: np.ndarray) -> np.ndarray:
    """Remove dark book-gutter shadows and uneven camera lighting without eroding niqqud dots."""
    h, w = gray.shape
    ksize = max(31, (min(h, w) // 14) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ksize, ksize))
    bg = cv2.dilate(gray, kernel)
    bg = cv2.GaussianBlur(bg.astype(np.float32), (0, 0), ksize / 2.5)
    flat = np.clip(gray.astype(np.float32) / np.maximum(bg, 1.0) * 255.0, 0, 255)
    return flat.astype(np.uint8)


def estimate_skew_angle(gray: np.ndarray) -> float:
    h, w = gray.shape
    small = cv2.resize(gray, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
    _, bw = cv2.threshold(small, 180, 255, cv2.THRESH_BINARY_INV)
    sh, sw = bw.shape
    bw[: int(sh * 0.05), :] = 0
    bw[int(sh * 0.95) :, :] = 0
    bw[:, : int(sw * 0.05)] = 0
    bw[:, int(sw * 0.95) :] = 0
    if np.count_nonzero(bw) < 500:
        return 0.0

    best_angle = 0.0
    best_score = -1.0
    center = (sw / 2.0, sh / 2.0)
    for ang in np.linspace(-3.0, 3.0, 61):
        M = cv2.getRotationMatrix2D(center, float(ang), 1.0)
        rot = cv2.warpAffine(bw, M, (sw, sh), flags=cv2.INTER_NEAREST, borderValue=0)
        proj = rot.sum(axis=1).astype(np.float64)
        score = float(np.sum(np.diff(proj) ** 2))
        if score > best_score:
            best_score = score
            best_angle = float(ang)
    return round(best_angle, 2)


def compute_dhash(gray: np.ndarray, hash_size: int = 16) -> str:
    resized = cv2.resize(gray, (hash_size + 1, hash_size), interpolation=cv2.INTER_AREA)
    diff = resized[:, 1:] > resized[:, :-1]
    bits = "".join("1" if b else "0" for b in diff.flatten())
    return f"{int(bits, 2):0{hash_size * hash_size // 4}x}"


def _worker_process_page(task: dict) -> dict:
    pno = task["pno"]
    pdf_path = task["pdf_path"]
    pages_dir = Path(task["pages_dir"])
    tess_out_dir = Path(task["tess_out_dir"])
    tess_bin = task["tess_bin"]
    tessdata_dir = task["tessdata_dir"]
    dpi = task["dpi"]
    is_color = task["is_color"]
    is_sparse_page = task["is_sparse_page"]
    flatten_illum = task["flatten_illumination"]

    out_json = tess_out_dir / f"page_{pno:03d}.json"
    if out_json.exists():
        cached = json.loads(out_json.read_text(encoding="utf-8"))
        if cached.get("tesseract_mean_confidence") is not None or cached.get("tesseract_word_count", 0) > 0:
            lines = cached.get("tesseract_text", "").splitlines()
            return {
                "pdf_page_number": pno,
                "dhash": cached["dhash"],
                "skew": cached["skew_corrected_deg"],
                "words": cached["tesseract_word_count"],
                "conf": cached["tesseract_mean_confidence"],
                "first_line": lines[0] if lines else "",
            }

    doc = pymupdf.open(pdf_path)
    pix = doc[pno - 1].get_pixmap(dpi=dpi, alpha=False)
    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    doc.close()

    skew_applied = 0.0
    if is_color:
        arr_f = arr.astype(np.float32)
        blur = cv2.GaussianBlur(arr_f, (0, 0), 1.0)
        out_img = np.clip(arr_f + 0.4 * (arr_f - blur), 0, 255).astype(np.uint8)
        gray_for_hash = cv2.cvtColor(out_img, cv2.COLOR_RGB2GRAY)
    else:
        gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
        if flatten_illum:
            gray = flatten_page_illumination(gray)
        est_skew = estimate_skew_angle(gray)
        if abs(est_skew) >= 0.3:
            skew_applied = est_skew
            h, w = gray.shape
            M = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), est_skew, 1.0)
            gray = cv2.warpAffine(gray, M, (w, h), flags=cv2.INTER_LANCZOS4, borderValue=255)

        gf = gray.astype(np.float32)
        p_high = max(228.0, float(np.percentile(gf, 90)))
        p_low = min(45.0, float(np.percentile(gf, 1)))
        stretched = np.clip((gf - p_low) / max(1.0, (p_high - p_low)), 0.0, 1.0)
        gamma_adj = (stretched ** 1.15) * 255.0
        blur = cv2.GaussianBlur(gamma_adj, (0, 0), 1.0)
        sharp = np.clip(gamma_adj + 0.65 * (gamma_adj - blur), 0, 255).astype(np.uint8)
        sharp[sharp > 247] = 255

        ys, xs = np.where(sharp < 235)
        if len(ys) > 20:
            pad = 60
            out_img = sharp[
                max(0, int(ys.min()) - pad) : min(sharp.shape[0], int(ys.max()) + pad),
                max(0, int(xs.min()) - pad) : min(sharp.shape[1], int(xs.max()) + pad),
            ]
        else:
            out_img = sharp
        gray_for_hash = out_img

    dhash = compute_dhash(gray_for_hash)
    out_png = pages_dir / f"page_{pno:03d}.png"
    Image.fromarray(out_img, mode="L" if out_img.ndim == 2 else "RGB").save(out_png, optimize=False)

    lang = "heb+eng" if is_color else "heb"
    psm = "3" if is_sparse_page else "6"
    proc = subprocess.run(
        [tess_bin, str(out_png), "stdout", "--tessdata-dir", tessdata_dir, "-l", lang, "--psm", psm, "tsv"],
        capture_output=True,
        text=True,
        check=True,
    )
    reader = csv.DictReader(proc.stdout.splitlines(), delimiter="\t", quoting=csv.QUOTE_NONE)
    lines_map: dict[tuple[int, int, int], list[str]] = {}
    confs: list[float] = []
    low_conf_words: list[dict] = []

    for row in reader:
        try:
            lvl = int(row["level"])
            conf = float(row["conf"])
        except Exception:
            continue
        txt = (row.get("text") or "").strip()
        if lvl == 5 and txt:
            key = (int(row["block_num"]), int(row["par_num"]), int(row["line_num"]))
            lines_map.setdefault(key, []).append(txt)
            if conf >= 0:
                confs.append(conf)
                if conf < 75.0:
                    low_conf_words.append({"text": txt, "conf": round(conf, 2)})

    rec_lines = []
    prev_bp = None
    for key in sorted(lines_map.keys()):
        bp = (key[0], key[1])
        if prev_bp is not None and bp != prev_bp:
            rec_lines.append("")
        rec_lines.append(" ".join(lines_map[key]))
        prev_bp = bp

    raw_text = "\n".join(rec_lines).strip()
    mean_conf = round(float(np.mean(confs)) / 100.0, 4) if confs else None

    result = {
        "pdf_page_number": pno,
        "preprocessed_image": str(out_png),
        "image_size": [int(out_img.shape[1]), int(out_img.shape[0])],
        "skew_corrected_deg": skew_applied,
        "dhash": dhash,
        "tesseract_lang": lang,
        "tesseract_word_count": len(confs),
        "tesseract_mean_confidence": mean_conf,
        "low_confidence_words": low_conf_words[:25],
        "tesseract_text": raw_text,
    }
    out_json.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "pdf_page_number": pno,
        "dhash": dhash,
        "skew": skew_applied,
        "words": len(confs),
        "conf": mean_conf,
        "first_line": rec_lines[0] if rec_lines else "",
    }


def prepare_vision_batches(work_dir: Path, config: dict, total_pages: int, batch_size: int = 10) -> list[dict]:
    tess_dir = work_dir / "tesseract_baseline"
    batch_in_dir = work_dir / "batch_inputs"
    vision_out_dir = work_dir / "vision_ocr"
    batch_in_dir.mkdir(parents=True, exist_ok=True)
    vision_out_dir.mkdir(parents=True, exist_ok=True)

    tess_pages = {
        pno: json.loads((tess_dir / f"page_{pno:03d}.json").read_text(encoding="utf-8"))
        for pno in range(1, total_pages + 1)
    }

    layout = config.get("layout", {})
    fm_pages = list(layout.get("front_matter_pdf_pages", []))
    em_pages = list(layout.get("end_matter_pdf_pages", []))
    narr_start, narr_end = layout.get("narrative_pdf_page_range", [1, total_pages])
    offset = layout.get("printed_minus_pdf_offset")
    ch_ill_map = {int(v["pdf_page"]): int(k) for k, v in layout.get("chapter_illustrations", {}).items()}

    batches: list[tuple[int, list[int]]] = []
    b_counter = 0
    prelim_pages = sorted(set(fm_pages + em_pages))
    if prelim_pages:
        batches.append((b_counter, prelim_pages))
        b_counter += 1

    narrative_pages = [p for p in range(narr_start, narr_end + 1) if p not in prelim_pages]
    for i in range(0, len(narrative_pages), batch_size):
        batches.append((b_counter, narrative_pages[i : i + batch_size]))
        b_counter += 1

    manifest = []
    for b_id, pnos in batches:
        pages_payload = []
        img_paths = []
        for pno in pnos:
            tp = tess_pages[pno]
            img_paths.append(tp["preprocessed_image"])
            prev_tail = None
            next_head = None
            if pno > 1 and (pno - 1) in tess_pages:
                plines = [ln for ln in tess_pages[pno - 1]["tesseract_text"].splitlines() if ln.strip()]
                prev_tail = "\n".join(plines[-3:]) if plines else ""
            if pno < total_pages and (pno + 1) in tess_pages:
                nlines = [ln for ln in tess_pages[pno + 1]["tesseract_text"].splitlines() if ln.strip()]
                next_head = "\n".join(nlines[:4]) if nlines else ""

            ch_ctx = None
            if narr_start <= pno <= narr_end:
                ch_ctx = {
                    "is_chapter_opening_hint": pno in ch_ill_map,
                    "chapter_number_hint": ch_ill_map.get(pno),
                    "expected_printed_page": (pno + offset) if offset is not None else None,
                }

            pages_payload.append(
                {
                    "pdf_page_number": pno,
                    "image_path": tp["preprocessed_image"],
                    "chapter_context": ch_ctx,
                    "tesseract_mean_confidence": tp["tesseract_mean_confidence"],
                    "tesseract_word_count": tp["tesseract_word_count"],
                    "low_confidence_words": tp["low_confidence_words"],
                    "tesseract_draft": tp["tesseract_text"],
                    "prev_page_tail_draft": prev_tail,
                    "next_page_head_draft": next_head,
                }
            )

        in_file = batch_in_dir / f"batch_{b_id:02d}_input.json"
        out_file = vision_out_dir / f"batch_{b_id:02d}.json"
        in_file.write_text(
            json.dumps(
                {"batch_id": b_id, "pdf_pages": pnos, "output_path": str(out_file), "pages": pages_payload},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        manifest.append(
            {
                "batch_id": b_id,
                "pdf_pages": pnos,
                "image_paths": img_paths,
                "input_path": str(in_file),
                "output_path": str(out_file),
            }
        )

    (batch_in_dir / "batches_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def run_preprocess_and_baseline(
    pdf_path: Path,
    config_path: Path,
    work_dir: Path,
    toolchain_dir: Path,
    dpi: int = 300,
    batch_size: int = 10,
    flatten_illumination: bool = False,
) -> dict:
    work_dir.mkdir(parents=True, exist_ok=True)
    pages_dir = work_dir / "pages_preprocessed"
    tess_out_dir = work_dir / "tesseract_baseline"
    assets_dir = work_dir / "assets"
    pages_dir.mkdir(parents=True, exist_ok=True)
    tess_out_dir.mkdir(parents=True, exist_ok=True)

    local_pdf = work_dir / "source_book.pdf"
    if not local_pdf.exists():
        shutil.copy2(pdf_path, local_pdf)

    config = json.loads(config_path.read_text(encoding="utf-8"))
    layout = config.get("layout", {})
    color_pages = set(layout.get("color_pdf_pages", []))
    sparse_pages = set(layout.get("front_matter_pdf_pages", []) + layout.get("end_matter_pdf_pages", []))

    tess_bin = str(toolchain_dir / "mamba/envs/ocr/bin/tesseract")
    tessdata_dir = str(toolchain_dir / "tessdata")

    doc = pymupdf.open(str(local_pdf))
    total_pages = len(doc)
    assets_manifest = extract_book_assets(doc, config, assets_dir)
    doc.close()

    tasks = [
        {
            "pno": pno,
            "pdf_path": str(local_pdf),
            "pages_dir": str(pages_dir),
            "tess_out_dir": str(tess_out_dir),
            "tess_bin": tess_bin,
            "tessdata_dir": tessdata_dir,
            "dpi": dpi,
            "is_color": pno in color_pages,
            "is_sparse_page": pno in sparse_pages,
            "flatten_illumination": flatten_illumination,
        }
        for pno in range(1, total_pages + 1)
    ]

    workers = min(15, os.cpu_count() or 4)
    summaries = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(_worker_process_page, t): t["pno"] for t in tasks}
        for fut in as_completed(futs):
            summaries.append(fut.result())

    summaries.sort(key=lambda x: x["pdf_page_number"])

    duplicates = []
    for i in range(len(summaries)):
        h1 = int(summaries[i]["dhash"], 16)
        for j in range(i + 1, len(summaries)):
            h2 = int(summaries[j]["dhash"], 16)
            dist = (h1 ^ h2).bit_count()
            if dist <= 10:
                duplicates.append(
                    {
                        "page_a": summaries[i]["pdf_page_number"],
                        "page_b": summaries[j]["pdf_page_number"],
                        "hamming_distance": dist,
                    }
                )

    valid_confs = [s["conf"] for s in summaries if s["conf"] is not None]
    preproc_report = {
        "total_pages_processed": len(summaries),
        "mean_ocr_confidence_overall": round(float(np.mean(valid_confs)), 4) if valid_confs else None,
        "total_tesseract_words": sum(s["words"] for s in summaries),
        "pages_deskewed_count": sum(1 for s in summaries if s["skew"] != 0.0),
        "near_duplicate_candidates": duplicates,
        "assets_extracted": len(assets_manifest.get("chapters", {})),
        "pages": summaries,
    }
    (work_dir / "preprocessing_summary.json").write_text(
        json.dumps(preproc_report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    batches = prepare_vision_batches(work_dir, config, total_pages, batch_size=batch_size)
    preproc_report["vision_batches_prepared"] = len(batches)
    return preproc_report
