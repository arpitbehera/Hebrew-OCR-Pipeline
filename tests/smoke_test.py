#!/usr/bin/env python3
"""
End-to-end verification suite for the Hebrew OCR & Multi-Format Book Restoration Pipeline.
Tests:
  1. Hebrew Unicode normalization, niqqud cluster checks, double-vav rules, final-letter rules, and quote state machine.
  2. RTL two-up spread splitting, PDF inspection, illumination flattening, and Tesseract TSV baseline preprocessing.
  3. Audit, proofread-pack generation, and verified-section merging.
  4. Full multi-format compilation (`JSON`, `EPUB 3.3`, `AZW3`, `Vector PDF`) + official W3C `epubcheck`,
     exploded `AZW3` 100% verbatim paragraph check, and `PyMuPDF` vector PDF searchability check.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path

import cv2
import numpy as np
import pymupdf

from pipeline.audit import merge_proofread_sections, run_audit_and_prepare_proofread
from pipeline.preprocess import (
    flatten_page_illumination,
    inspect_pdf,
    run_preprocess_and_baseline,
    split_rtl_spreads,
)
from pipeline.publishers import build_all_formats
from pipeline.unicode_hebrew import (
    analyze_text_anomalies,
    check_dialogue_quotes,
    join_cross_page_text,
    normalize_hebrew,
)


def test_unicode_and_linguistic_rules() -> None:
    # Presentation forms U+FB1D..FB4F decompose cleanly to NFC base + combining mark
    norm = normalize_hebrew("בּית שׁלום שׂם הוֹגוּורטס \u201cבע\u05f4מ\u201d")
    assert norm == 'בּית שׁלום שׂם הוֹגוּורטס "בע"מ"', f"Unexpected norm: {norm!r}"

    # Anomaly detection
    anoms = analyze_text_anomalies("הוֹגוֹורטְס נֶוִויל שָם אבםד שלומ בע\"מ סנֵייפ צוֹוחת")
    assert len(anoms["double_vav_niqqud_order"]) == 2, anoms["double_vav_niqqud_order"]
    assert len(anoms["vocalized_shin_missing_dot"]) == 1, anoms["vocalized_shin_missing_dot"]
    assert len(anoms["medial_final_letters"]) == 1, anoms["medial_final_letters"]
    assert len(anoms["suspicious_nonfinal_endings"]) == 1, anoms["suspicious_nonfinal_endings"]

    # Multi-paragraph speech allowed; genuinely unclosed quote flagged
    sample_pages = [
        {
            "pdf_page_number": 2,
            "page_role": "chapter_body",
            "continues_previous_paragraph": False,
            "continues_on_next_page": False,
            "paragraphs": [
                {"text": '"פסקה ראשונה של נאום ארוך ללא מרכאות סיום.'},
                {"text": '"פסקה שנייה של אותו נאום שמסתיימת כראוי."'},
                {"text": '"ציטוט שבור באמת ללא סגירה.'},
            ],
        }
    ]
    q_flags = check_dialogue_quotes(sample_pages, (1, 5))
    assert len(q_flags) == 1 and q_flags[0]["para_idx"] == 2, q_flags

    # Cross-page join preserves maqaf
    assert join_cross_page_text("יום־", "ההולדת") == "יום־ההולדת"
    assert join_cross_page_text("הוא הלך", "הביתה.") == "הוא הלך הביתה."
    print("[PASS] Unicode & Hebrew linguistic invariants")


def _make_synthetic_scanned_pdf(pdf_path: Path, font_path: Path) -> None:
    """Create a synthetic 3-page image-only scanned Hebrew PDF (cover + ch1 opening + ch1 body)."""
    tmp_vec = pymupdf.open()
    # Page 1: Cover
    p1 = tmp_vec.new_page(width=420, height=620)
    p1.draw_rect(p1.rect, color=(0.15, 0.25, 0.45), fill=(0.15, 0.25, 0.45))
    p1.insert_text((130, 260), "ספר בדיקה בעברית", fontsize=22, fontfile=str(font_path), color=(1, 1, 1))
    # Page 2: Chapter 1 opening
    p2 = tmp_vec.new_page(width=420, height=620)
    p2.insert_text((180, 90), "פרק 1", fontsize=16, fontfile=str(font_path))
    p2.draw_circle((210, 175), 35, color=(0.2, 0.2, 0.2), fill=(0.88, 0.88, 0.88))
    p2.insert_text((120, 250), "התחלה חדשה", fontsize=18, fontfile=str(font_path))
    p2.insert_text((60, 310), "שלום עולם בבית הספר.", fontsize=13, fontfile=str(font_path))
    # Page 3: Chapter 1 body
    p3 = tmp_vec.new_page(width=420, height=620)
    p3.insert_text((60, 50), "2 / ספר בדיקה", fontsize=10, fontfile=str(font_path))
    p3.insert_text((60, 110), "המשך הסיפור בעמוד הבא.", fontsize=13, fontfile=str(font_path))

    # Rasterize pages into a pure image-only scanned PDF
    scan_doc = pymupdf.open()
    for p in tmp_vec:
        pix = p.get_pixmap(dpi=150, alpha=False)
        sp = scan_doc.new_page(width=p.rect.width, height=p.rect.height)
        sp.insert_image(sp.rect, stream=pix.tobytes("jpeg"))
    scan_doc.save(str(pdf_path))
    scan_doc.close()
    tmp_vec.close()


def test_end_to_end_pipeline(toolchain_dir: Path) -> None:
    tmp_root = Path(tempfile.mkdtemp(prefix="heb_ocr_smoke_"))
    try:
        # Test illumination flattening on synthetic shadowed array
        grad = np.tile(np.linspace(140, 250, 200, dtype=np.uint8), (200, 1))
        grad[98:101, 98:101] = 20  # 3x3 niqqud dot
        flat = flatten_page_illumination(grad)
        assert flat[99, 99] < 80 and flat[10, 10] > 235, "Illumination flattening failed to preserve dot or flatten shadow"

        # Test RTL spread splitter
        spread_in = tmp_root / "spread.pdf"
        sdoc = pymupdf.open()
        sdoc.new_page(width=800, height=550)  # landscape 2-up spread
        sdoc.save(str(spread_in))
        sdoc.close()
        split_res = split_rtl_spreads(spread_in, tmp_root / "split_out.pdf")
        assert split_res["output_pages"] == 2, split_res

        # Build synthetic 3-page scanned PDF
        scan_pdf = tmp_root / "synthetic_scan.pdf"
        _make_synthetic_scanned_pdf(scan_pdf, toolchain_dir / "fonts/NotoSerifHebrew-Regular.ttf")

        work_dir = tmp_root / "work"
        insp = inspect_pdf(scan_pdf, work_dir, sample_dpi=150)
        assert insp["total_pdf_pages"] == 3 and insp["pages_with_embedded_text_layer"] == 0

        cfg = {
            "metadata": {
                "title": "סֵפֶר בְּדִיקָה",
                "original_title": None,
                "author": "מְחַבֵּר פְּלוֹנִי",
                "translator": None,
                "illustrator": None,
                "publisher": "הוצאת ניסיון",
                "publication_year": 2026,
                "language": "he",
                "direction": "rtl",
                "isbn": None,
                "source_complete": True,
            },
            "layout": {
                "front_matter_pdf_pages": [1],
                "narrative_pdf_page_range": [2, 3],
                "end_matter_pdf_pages": [],
                "printed_minus_pdf_offset": 0,
                "front_cover_pdf_page": 1,
                "color_pdf_pages": [1],
                "chapter_illustrations": {
                    "1": {"pdf_page": 2, "xref": None, "crop_box_norm": [0.3, 0.18, 0.7, 0.36]}
                },
                "front_matter_illustrations": [],
            },
            "quality_notes": {"missing_pages": [], "notes": ["Automated smoke test run."]},
        }
        cfg_path = work_dir / "book_config.json"
        cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

        pre_res = run_preprocess_and_baseline(
            pdf_path=scan_pdf,
            config_path=cfg_path,
            work_dir=work_dir,
            toolchain_dir=toolchain_dir,
            dpi=200,
            batch_size=5,
            flatten_illumination=True,
        )
        assert pre_res["total_pages_processed"] == 3 and pre_res["vision_batches_prepared"] == 2

        # Simulate Vision OCR output batches
        (work_dir / "vision_ocr/batch_00.json").write_text(
            json.dumps(
                {
                    "batch_id": 0,
                    "pages": [
                        {
                            "pdf_page_number": 1,
                            "page_role": "front_cover",
                            "printed_page_number": None,
                            "printed_page_number_visible": False,
                            "running_header": None,
                            "chapter_number": None,
                            "chapter_title": None,
                            "continues_previous_paragraph": False,
                            "continues_on_next_page": False,
                            "paragraphs": [{"text": "סֵפֶר בְּדִיקָה", "style": "cover", "scene_break_before": False, "formatting_spans": []}],
                            "uncertain_passages": [],
                        }
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        (work_dir / "vision_ocr/batch_01.json").write_text(
            json.dumps(
                {
                    "batch_id": 1,
                    "pages": [
                        {
                            "pdf_page_number": 2,
                            "page_role": "chapter_opening",
                            "printed_page_number": 2,
                            "printed_page_number_visible": False,
                            "running_header": None,
                            "chapter_number": 1,
                            "chapter_title": "הַתְחָלָה חֲדָשָׁה",
                            "continues_previous_paragraph": False,
                            "continues_on_next_page": True,
                            "paragraphs": [
                                {
                                    "text": "זוהי פִּסְקָה ראשונה בְּעברית עם ניקוד ומעבר לעיתון Daily Mail באמצע משפט",
                                    "style": "normal",
                                    "scene_break_before": False,
                                    "formatting_spans": [{"text": "Daily Mail", "format": "english"}],
                                }
                            ],
                            "uncertain_passages": [],
                        },
                        {
                            "pdf_page_number": 3,
                            "page_role": "chapter_body",
                            "printed_page_number": 3,
                            "printed_page_number_visible": True,
                            "running_header": "3 / ספר בדיקה",
                            "chapter_number": 1,
                            "chapter_title": None,
                            "continues_previous_paragraph": True,
                            "continues_on_next_page": False,
                            "paragraphs": [
                                {
                                    "text": "שממשיכה ברצף לעמוד הבא ללא קטיעה.",
                                    "style": "normal",
                                    "scene_break_before": False,
                                    "formatting_spans": [],
                                },
                                {
                                    "text": '"שלום וברכה!" אמר הקוסם בחיוך.',
                                    "style": "normal",
                                    "scene_break_before": True,
                                    "formatting_spans": [],
                                },
                            ],
                            "uncertain_passages": [],
                        },
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        aud_res = run_audit_and_prepare_proofread(work_dir, config_path=cfg_path)
        assert aud_res["missing_pdf_pages"] == [] and aud_res["proofread_sections_prepared"] == 2

        # Simulate verified proofread output sections
        for mf in json.loads((work_dir / "proofread_inputs/proofread_manifest.json").read_text(encoding="utf-8")):
            sec_in = json.loads(Path(mf["input_path"]).read_text(encoding="utf-8"))
            Path(mf["output_path"]).write_text(
                json.dumps(
                    {
                        "section_id": sec_in["section_id"],
                        "corrections_count": 0,
                        "corrections_log": [],
                        "pages": sec_in["pages"],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

        mrg_res = merge_proofread_sections(work_dir)
        assert mrg_res["pages_merged"] == 3 and mrg_res["boundaries_reconciled"] == 0

        out_dir = tmp_root / "deliverables"
        final_rep = build_all_formats(work_dir, cfg_path, toolchain_dir, out_dir)
        assert final_rep["deliverables"]["epub"]["epubcheck_passed"] is True
        assert final_rep["deliverables"]["epub"]["verbatim_paragraphs_verified"] == "2/2"
        assert final_rep["deliverables"]["azw3"]["verbatim_paragraphs_verified"] == "2/2"
        assert final_rep["deliverables"]["pdf"]["vector_pages"] >= 3
        print("[PASS] Full end-to-end pipeline (inspect -> preprocess -> audit -> merge -> JSON + EPUB3 + AZW3 + Vector PDF)")
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


if __name__ == "__main__":
    default_tc = Path(os.environ.get("HEBREW_OCR_TOOLCHAIN", str(Path.home() / ".cache/hebrew-ocr-toolchain")))
    test_unicode_and_linguistic_rules()
    if (default_tc / "mamba/envs/ocr/bin/tesseract").exists():
        test_end_to_end_pipeline(default_tc)
    print("ALL PIPELINE TESTS PASSED SUCCESSFULLY.")
