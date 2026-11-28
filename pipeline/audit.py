"""
Deep module for Stage 3:
- Auditing Vision OCR output against Unicode/Hebrew orthographic invariants and Tesseract baseline
- Building a book-wide vocalized concordance to isolate rare niqqud typos
- Generating section-by-section independent visual proofreading packs
- Merging verified proofreading sections and reconciling page-boundary invariants
"""

from __future__ import annotations

import difflib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from .unicode_hebrew import (
    NIQQUD_RE,
    analyze_text_anomalies,
    check_dialogue_quotes,
    consonantal_tokens,
    normalize_hebrew,
    strip_niqqud,
)


def _normalize_page_inplace(p: dict) -> dict:
    if p.get("running_header"):
        p["running_header"] = normalize_hebrew(p["running_header"])
    if p.get("chapter_title"):
        p["chapter_title"] = normalize_hebrew(p["chapter_title"])
    for para in p.get("paragraphs", []):
        para["text"] = normalize_hebrew(para["text"]) or ""
        for sp in para.get("formatting_spans", []):
            sp["text"] = normalize_hebrew(sp["text"]) or ""
    clean_up = []
    for up in p.get("uncertain_passages", []):
        if isinstance(up, dict) and up.get("text"):
            clean_up.append({"text": normalize_hebrew(up["text"]) or "", "reason": str(up.get("reason", ""))})
        elif isinstance(up, str) and up.strip():
            clean_up.append({"text": up.strip(), "reason": "layout_or_scan_note"})
    p["uncertain_passages"] = clean_up
    return p


def run_audit_and_prepare_proofread(work_dir: Path, config_path: Path | None = None) -> dict:
    vision_dir = work_dir / "vision_ocr"
    tess_dir = work_dir / "tesseract_baseline"
    proof_in_dir = work_dir / "proofread_inputs"
    proof_out_dir = work_dir / "proofread_results"
    proof_in_dir.mkdir(parents=True, exist_ok=True)
    proof_out_dir.mkdir(parents=True, exist_ok=True)

    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path and config_path.exists() else {}
    layout = config.get("layout", {})
    preproc = json.loads((work_dir / "preprocessing_summary.json").read_text(encoding="utf-8"))
    total_expected = preproc["total_pages_processed"]

    narr_start, narr_end = layout.get("narrative_pdf_page_range", [1, total_expected])
    offset = layout.get("printed_minus_pdf_offset")

    pages_by_num: dict[int, dict] = {}
    for b_file in sorted(vision_dir.glob("batch_*.json")):
        data = json.loads(b_file.read_text(encoding="utf-8"))
        for p in data["pages"]:
            pno = p["pdf_page_number"]
            pages_by_num[pno] = _normalize_page_inplace(p)

    missing_pdf_pages = [i for i in range(1, total_expected + 1) if i not in pages_by_num]
    ordered_pages = [pages_by_num[k] for k in sorted(pages_by_num.keys())]

    pagination_issues = []
    continuity_mismatches = []
    tess_divergence_flags = []
    text_anomaly_summary = Counter()
    vocalized_concordance: dict[str, Counter] = defaultdict(Counter)
    chapter_headers = []

    for p in ordered_pages:
        pno = p["pdf_page_number"]
        if offset is not None and narr_start <= pno <= narr_end:
            exp_printed = pno + offset
            if p.get("printed_page_number") != exp_printed:
                pagination_issues.append(
                    {"pdf_page": pno, "got": p.get("printed_page_number"), "expected": exp_printed}
                )

        if p.get("page_role") == "chapter_opening":
            chapter_headers.append(
                {
                    "pdf_page": pno,
                    "printed_page": p.get("printed_page_number"),
                    "chapter_number": p.get("chapter_number"),
                    "chapter_title": p.get("chapter_title"),
                }
            )

        if narr_start <= pno < narr_end and (pno + 1) in pages_by_num:
            p_next = pages_by_num[pno + 1]
            c_out = bool(p.get("continues_on_next_page"))
            c_in = bool(p_next.get("continues_previous_paragraph"))
            if p_next.get("page_role") == "chapter_opening" and (c_out or c_in):
                continuity_mismatches.append({"boundary": [pno, pno + 1], "reason": "chapter_opening_cannot_continue"})
            elif c_out != c_in:
                continuity_mismatches.append({"boundary": [pno, pno + 1], "c_out": c_out, "c_in": c_in})

        # Consonantal comparison against Tesseract baseline
        body_str = "\n".join(para["text"] for para in p.get("paragraphs", []))
        if p.get("chapter_title"):
            body_str = f"פרק {p.get('chapter_number')}\n{p.get('chapter_title')}\n" + body_str
        if p.get("running_header"):
            body_str = p["running_header"] + "\n" + body_str
        tess_file = tess_dir / f"page_{pno:03d}.json"
        if tess_file.exists() and narr_start <= pno <= narr_end:
            t_toks = consonantal_tokens(json.loads(tess_file.read_text(encoding="utf-8"))["tesseract_text"])
            v_toks = consonantal_tokens(body_str)
            if len(t_toks) > 20:
                ratio = difflib.SequenceMatcher(None, v_toks, t_toks).ratio()
                if ratio < 0.90 or abs(len(v_toks) - len(t_toks)) > max(12, int(0.08 * len(t_toks))):
                    tess_divergence_flags.append(
                        {"pdf_page": pno, "similarity": round(ratio, 4), "vision_words": len(v_toks), "tess_words": len(t_toks)}
                    )

        for para in p.get("paragraphs", []):
            anoms = analyze_text_anomalies(para["text"])
            for k, items in anoms.items():
                text_anomaly_summary[k] += len(items)
            for w in re.findall(r"[\u05D0-\u05EA\u0591-\u05C7']+", para["text"]):
                if NIQQUD_RE.search(w):
                    vocalized_concordance[strip_niqqud(w)][w] += 1

    quote_flags = check_dialogue_quotes(ordered_pages, (narr_start, narr_end))
    quote_flags_by_page: dict[int, list[dict]] = defaultdict(list)
    for qf in quote_flags:
        quote_flags_by_page[qf["pdf_page"]].append(qf)

    # Save merged pre-proofread pages & audit report
    (work_dir / "vision_pages_merged.json").write_text(
        json.dumps(ordered_pages, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    niqqud_variants = {
        skel: dict(cnts.most_common()) for skel, cnts in sorted(vocalized_concordance.items()) if len(cnts) > 1
    }

    audit_report = {
        "pages_loaded": len(ordered_pages),
        "missing_pdf_pages": missing_pdf_pages,
        "chapters_detected": len(chapter_headers),
        "chapter_headers": chapter_headers,
        "pagination_issues": pagination_issues,
        "continuity_mismatches": continuity_mismatches,
        "tess_divergence_flags": tess_divergence_flags,
        "text_anomaly_counts": dict(text_anomaly_summary),
        "dialogue_quote_anomalies": quote_flags,
        "distinct_vocalized_skeletons": len(vocalized_concordance),
        "vocalized_variants_count": len(niqqud_variants),
    }
    (work_dir / "audit_report.json").write_text(json.dumps(audit_report, ensure_ascii=False, indent=2), encoding="utf-8")

    # Build proofreading sections: Section 0 (front/end matter) + Sections 1..N (chapters)
    ch_starts = [p["pdf_page_number"] for p in ordered_pages if p.get("page_role") == "chapter_opening"]
    prelim_pnos = [p["pdf_page_number"] for p in ordered_pages if not (narr_start <= p["pdf_page_number"] <= narr_end)]

    sections = []
    if prelim_pnos:
        sections.append({"section_id": 0, "title": "Front & End Matter + TOC Cross-Check", "pdf_pages": prelim_pnos})

    if ch_starts:
        for idx, s_pno in enumerate(ch_starts):
            e_pno = (ch_starts[idx + 1] - 1) if (idx + 1 < len(ch_starts)) else narr_end
            cnum = pages_by_num[s_pno].get("chapter_number") or (idx + 1)
            ctitle = pages_by_num[s_pno].get("chapter_title") or f"Chapter {cnum}"
            sections.append({"section_id": cnum, "title": f"Chapter {cnum}: {ctitle}", "pdf_pages": list(range(s_pno, e_pno + 1))})
    else:
        sections.append({"section_id": 1, "title": "Main Text", "pdf_pages": list(range(narr_start, narr_end + 1))})

    manifest = []
    for sec in sections:
        sid = sec["section_id"]
        pnos = sec["pdf_pages"]
        sec_pages = [pages_by_num[pno] for pno in pnos if pno in pages_by_num]
        flags = []

        for p in sec_pages:
            pno = p["pdf_page_number"]
            if p.get("uncertain_passages"):
                flags.append({"pdf_page": pno, "type": "uncertain_passage", "detail": p["uncertain_passages"]})
            for qf in quote_flags_by_page.get(pno, []):
                flags.append({"pdf_page": pno, "para_idx": qf["para_idx"], "type": "quote_anomaly_check", "preview": qf["preview"]})

            for p_idx, para in enumerate(p.get("paragraphs", [])):
                txt = para["text"]
                anoms = analyze_text_anomalies(txt)
                for ctx in anoms["double_vav_niqqud_order"]:
                    flags.append({"pdf_page": pno, "para_idx": p_idx, "type": "double_vav_niqqud_order", "context": ctx})
                for ctx in anoms["vocalized_shin_missing_dot"]:
                    flags.append({"pdf_page": pno, "para_idx": p_idx, "type": "vocalized_shin_missing_dot_check", "context": ctx})
                for ctx in anoms["medial_final_letters"] + anoms["suspicious_nonfinal_endings"]:
                    flags.append({"pdf_page": pno, "para_idx": p_idx, "type": "final_letter_check", "context": ctx})

                for w in re.findall(r"[\u05D0-\u05EA\u0591-\u05C7']+", txt):
                    if NIQQUD_RE.search(w):
                        counts = vocalized_concordance[strip_niqqud(w)]
                        if len(counts) > 1:
                            top_form, top_cnt = counts.most_common(1)[0]
                            my_cnt = counts[w]
                            if w != top_form and my_cnt <= 5 and top_cnt >= 6:
                                flags.append(
                                    {
                                        "pdf_page": pno,
                                        "para_idx": p_idx,
                                        "type": "minority_niqqud_variant_check",
                                        "word_in_text": w,
                                        "dominant_form_in_book": f"{top_form} (x{top_cnt} vs x{my_cnt})",
                                    }
                                )

                if para.get("style", "normal") != "normal" or para.get("scene_break_before"):
                    flags.append(
                        {
                            "pdf_page": pno,
                            "para_idx": p_idx,
                            "type": "special_formatting_verify",
                            "style": para.get("style"),
                            "scene_break_before": para.get("scene_break_before"),
                            "preview": txt[:65],
                        }
                    )

        in_path = proof_in_dir / f"section_{sid:02d}_input.json"
        out_path = proof_out_dir / f"section_{sid:02d}_proofread.json"
        in_path.write_text(
            json.dumps(
                {
                    "section_id": sid,
                    "title": sec["title"],
                    "pdf_pages": pnos,
                    "output_path": str(out_path),
                    "flagged_items_count": len(flags),
                    "flagged_items": flags,
                    "pages": sec_pages,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        manifest.append(
            {
                "section_id": sid,
                "title": sec["title"],
                "pdf_pages": pnos,
                "flags_count": len(flags),
                "input_path": str(in_path),
                "output_path": str(out_path),
            }
        )

    (proof_in_dir / "proofread_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    audit_report["proofread_sections_prepared"] = len(manifest)
    audit_report["total_flagged_items"] = sum(m["flags_count"] for m in manifest)
    return audit_report


def merge_proofread_sections(work_dir: Path) -> dict:
    manifest = json.loads((work_dir / "proofread_inputs/proofread_manifest.json").read_text(encoding="utf-8"))
    pages_by_num: dict[int, dict] = {}
    all_corrections = []

    for item in manifest:
        sid = item["section_id"]
        d = json.loads(Path(item["output_path"]).read_text(encoding="utf-8"))
        for c in d.get("corrections_log", []):
            all_corrections.append({"section_id": sid, **c})
        for p in d["pages"]:
            p_norm = _normalize_page_inplace(p)
            # Keep only valid dict entries in uncertain_passages
            p_norm["uncertain_passages"] = [
                up for up in p_norm.get("uncertain_passages", []) if isinstance(up, dict) and up.get("text")
            ]
            pages_by_num[p_norm["pdf_page_number"]] = p_norm

    ordered_pnos = sorted(pages_by_num.keys())
    reconciled_boundaries = 0
    for i in range(len(ordered_pnos) - 1):
        p_cur = pages_by_num[ordered_pnos[i]]
        p_nxt = pages_by_num[ordered_pnos[i + 1]]
        if p_cur.get("page_role") not in ("chapter_opening", "chapter_body") or p_nxt.get("page_role") not in (
            "chapter_opening",
            "chapter_body",
        ):
            continue
        if p_nxt.get("page_role") == "chapter_opening":
            p_cur["continues_on_next_page"] = False
            p_nxt["continues_previous_paragraph"] = False
        elif bool(p_cur.get("continues_on_next_page")) != bool(p_nxt.get("continues_previous_paragraph")):
            if p_nxt.get("paragraphs") and p_nxt["paragraphs"][0].get("scene_break_before"):
                p_cur["continues_on_next_page"] = False
                p_nxt["continues_previous_paragraph"] = False
            else:
                p_cur["continues_on_next_page"] = bool(p_nxt.get("continues_previous_paragraph"))
            reconciled_boundaries += 1

    merged = [pages_by_num[k] for k in ordered_pnos]
    (work_dir / "final_pages_verified.json").write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    (work_dir / "proofread_all_corrections.json").write_text(
        json.dumps(all_corrections, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {
        "pages_merged": len(merged),
        "total_corrections_logged": len(all_corrections),
        "boundaries_reconciled": reconciled_boundaries,
        "output_path": str(work_dir / "final_pages_verified.json"),
    }
