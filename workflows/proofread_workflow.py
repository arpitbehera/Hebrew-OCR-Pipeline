"""
Parameterized Antigravity `run_workflow` script for Stage 3B: Independent Visual Proofreading.

Invoke via `run_workflow`:
  ScriptPath = "/path/to/Hebrew-OCR-Pipeline/workflows/proofread_workflow.py"
  Args = {"work_dir": "/path/to/work_dir", "wave_size": 10}
"""

import json
from pathlib import Path

WORK_DIR = Path(args["work_dir"])
WAVE_SIZE = int(args.get("wave_size", 10))
MANIFEST_PATH = WORK_DIR / "proofread_inputs/proofread_manifest.json"
PAGES_IMG_DIR = WORK_DIR / "pages_preprocessed"

sections = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "section_id": {"type": "integer"},
        "pages_verified": {"type": "integer"},
        "corrections_applied": {"type": "integer"},
        "output_path": {"type": "string"},
        "summary": {"type": "string"},
    },
    "required": ["section_id", "pages_verified", "corrections_applied", "output_path", "summary"],
}


def build_proofread_prompt(sec: dict) -> str:
    sid = sec["section_id"]
    title = sec["title"]
    pnos = sec["pdf_pages"]
    in_path = sec["input_path"]
    out_path = sec["output_path"]

    return f"""Perform an independent, forensic Hebrew proofreading pass for Section {sid:02d} ({title}, PDF pages {pnos}) against the 300-DPI preprocessed scans in `{PAGES_IMG_DIR}`.

## Step 1: Read Inputs & Scanned Pages
1. Read `{in_path}` (`pages` + `flagged_items`).
2. Visually inspect EVERY page PNG in `{pnos}` (`{PAGES_IMG_DIR}/page_XXX.png`) using parallel `read_file` calls.

## Step 2: Forensic Visual Proofreading Checklist
1. Verify EVERY item in `flagged_items` directly against the scan image:
   - `double_vav_niqqud_order`: Fix misplaced vowels on consonantal `וו` (`הוֹגוֹורטְס` -> `הוֹגווֹרטְס`, `נֶוִויל` -> `נֶווִיל`, `קְוִוידיץ'` -> `קְווִידיץ'`), preserving genuine mater-lectionis + consonantal-vav words (`צוֹוחת`, `מלוּוה`, `הוֹוה`).
   - `vocalized_shin_missing_dot_check`: Check whether `ש` has `שׁ`, `שׂ`, or genuinely lacks a top dot in print.
   - `minority_niqqud_variant_check`: DO NOT overwrite genuine full-on-first-mention vs. reduced-on-later-mention editorial vocalization! Fix ONLY genuine OCR misreadings where transcription disagrees with the ink on THAT page.
   - `quote_anomaly_check` & `final_letter_check`: Verify against the scan whether an odd quote or unusual ending is an OCR error or printed verbatim in the source edition.
   - `special_formatting_verify` & `uncertain_passage`: Verify `scene_break_before`, `style`, and `formatting_spans`; ensure `uncertain_passages` contains ONLY `{{"text": "...", "reason": "..."}}` objects for genuinely illegible ink.
2. Perform a full-page visual sweep across `{pnos}` for consonant confusions (`ב`/`כ`, `ד`/`ר`/`ך`, `ה`/`ח`/`ת`, `ו`/`ז`/`י`/`ן`, `ס`/`ם`), chapter numbers/titles, pagination, and cross-page continuity (`continues_previous_paragraph` / `continues_on_next_page`).

## Step 3: Write & Validate `{out_path}`
Write UTF-8 JSON (`{{"section_id": {sid}, "corrections_count": N, "corrections_log": [...], "pages": [...]}}`) to `{out_path}`, validate with `python3` that all pages `{pnos}` are present in order, and finish!"""


async def run_section(sec: dict):
    sid = sec["section_id"]
    out_path = Path(sec["output_path"])
    expected_pages = sec["pdf_pages"]

    if out_path.exists():
        try:
            d = json.loads(out_path.read_text(encoding="utf-8"))
            if [p["pdf_page_number"] for p in d.get("pages", [])] == expected_pages:
                log(f"Section {sid:02d} cached.")
                return {
                    "section_id": sid,
                    "pages_verified": len(expected_pages),
                    "corrections_applied": d.get("corrections_count", 0),
                    "output_path": str(out_path),
                    "summary": "cached",
                }
        except Exception:
            pass

    last_err = None
    for attempt in range(1, 4):
        try:
            res = await agent(
                prompt=build_proofread_prompt(sec),
                schema=RESULT_SCHEMA,
                role=f"Proofread Sec {sid:02d} ({sec['title'][:28]})",
                type_name="self",
                workspace="inherit",
            )
            d = json.loads(out_path.read_text(encoding="utf-8"))
            got_pages = [p["pdf_page_number"] for p in d.get("pages", [])]
            if got_pages != expected_pages:
                raise RuntimeError(f"Expected {expected_pages}, got {got_pages}")
            log(f"Section {sid:02d} verified ({len(got_pages)} pp, {res['corrections_applied']} fixes).")
            return res
        except Exception as e:
            last_err = str(e)
            log(f"Section {sid:02d} attempt {attempt} error: {last_err}")

    raise RuntimeError(f"Section {sid:02d} failed after 3 attempts: {last_err}")


total_waves = (len(sections) + WAVE_SIZE - 1) // WAVE_SIZE
all_r = []
for w_idx in range(0, len(sections), WAVE_SIZE):
    wave = sections[w_idx : w_idx + WAVE_SIZE]
    wave_num = (w_idx // WAVE_SIZE) + 1
    phase(f"Independent Proofreading Wave {wave_num}/{total_waves} (Sections {wave[0]['section_id']:02d}-{wave[-1]['section_id']:02d})")
    all_r.extend(await parallel(wave, run_section))

print(
    json.dumps(
        {
            "sections_verified": len(all_r),
            "pages_verified": sum(x["pages_verified"] for x in all_r),
            "total_corrections_applied": sum(x["corrections_applied"] for x in all_r),
        }
    )
)
