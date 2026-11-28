"""
Parameterized Antigravity `run_workflow` script for Stage 2: Full-Book Multimodal Vision OCR.

Invoke via `run_workflow`:
  ScriptPath = "/path/to/Hebrew-OCR-Pipeline/workflows/vision_ocr_workflow.py"
  Args = {"work_dir": "/path/to/work_dir", "wave_size": 12}
"""

import json
from pathlib import Path

WORK_DIR = Path(args["work_dir"])
WAVE_SIZE = int(args.get("wave_size", 12))
MANIFEST_PATH = WORK_DIR / "batch_inputs/batches_manifest.json"

batches = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

RESULT_SCHEMA = {
    "type": "object",
    "properties": {
        "batch_id": {"type": "integer"},
        "pages_completed": {"type": "integer"},
        "output_path": {"type": "string"},
        "notes": {"type": "string"},
    },
    "required": ["batch_id", "pages_completed", "output_path"],
}


def build_prompt(b: dict) -> str:
    b_id = b["batch_id"]
    pnos = b["pdf_pages"]
    in_path = b["input_path"]
    out_path = b["output_path"]
    img_list = "\n".join(f"  - {img_p}" for img_p in b["image_paths"])
    return f"""Perform expert Hebrew OCR and typographic reconstruction for Batch {b_id:02d} (PDF pages {pnos}).

## Step 1: Read Inputs in Parallel
In your FIRST turn, call `read_file` in parallel on:
1. Batch input metadata & Tesseract baseline draft: `{in_path}`
2. ALL {len(pnos)} preprocessed scanned page images:
{img_list}

## Step 2: Visual OCR & Proofreading Rules (CRITICAL)
Visually read EVERY line of EVERY PNG image yourself, using the Tesseract draft only to ensure zero skipped lines or words:
1. **Exact Hebrew Text & Niqqud**:
   - Preserve EVERY niqqud vowel, dagesh (`ּ`), shin dot (`שׁ`), and sin dot (`שׂ`) visibly printed on that word instance on the scan.
   - NEVER invent niqqud where absent on the scan, and NEVER modernize מלא/חסר spelling.
   - Store logical Unicode NFC order (`וֹ` holam male, `וּ` shuruq; on consonantal `וו` before a vowel, place the vowel on the SECOND `ו`).
   - Watch visually similar letters: `ב`/`כ`, `ד`/`ר`/`ך`, `ה`/`ח`/`ת`, `ו`/`ז`/`י`/`ן`, `ס`/`ם`, and final letters `ך ם ן ף ץ`.
2. **Punctuation, Maqaf, Dashes & Quotes**:
   - Top-aligned Hebrew maqaf joining compounds: `־` (`\\u05be`). Rejoin pure line-wrap hyphens seamlessly.
   - Spaced dashes: en-dash `–` (`\\u2013`). Straight `"` for dialogue/acronyms (`בע"מ`); straight `'` for nested quotes/geresh (`ג'`, `צ'`).
3. **Structure, Headers & Cross-Page Continuity**:
   - Record `printed_page_number` and `running_header`, and EXCLUDE running headers/page numbers from `paragraphs`.
   - On `chapter_opening` pages: set `chapter_number`, `chapter_title`, `printed_page_number_visible: false`, and exclude `פרק X` / `chapter_title` / illustration OCR noise from body `paragraphs`.
   - First-line right indent = new paragraph; flush-right after blank vertical gap = `"scene_break_before": true`.
   - Set `continues_previous_paragraph` and `continues_on_next_page` accurately by checking right-margin indentation and `prev_page_tail_draft` / `next_page_head_draft`.
4. **Formatting**:
   - Set `style` (`"normal"`, `"letter"`, `"poem"`, `"diary_bold_italic"`, `"inscription"`, `"sign"`, `"centered"`, `"front_matter"`, `"toc"`, `"cover"`) and inline `formatting_spans` (`"italic"`, `"bold"`, `"bold_italic"`, `"small_quote"`, `"english"`).
   - Use `uncertain_passages` (`[{{"text": "...", "reason": "..."}}]`) ONLY for genuinely illegible ink.

## Step 3: Write & Validate `{out_path}`
Write UTF-8 JSON (`{{"batch_id": {b_id}, "pages": [...]}}`) to `{out_path}`, validate with `python3` that all pages `{pnos}` are present in order with zero `\\ufffd` or `U+FB1D..FB4F` presentation forms, and finish!"""


async def process_batch(b: dict):
    b_id = b["batch_id"]
    out_path = Path(b["output_path"])
    expected_pages = b["pdf_pages"]

    if out_path.exists():
        try:
            data = json.loads(out_path.read_text(encoding="utf-8"))
            got_pages = [p["pdf_page_number"] for p in data.get("pages", [])]
            if got_pages == expected_pages:
                log(f"Batch {b_id:02d} cached ({len(got_pages)} pages).")
                return {"batch_id": b_id, "pages_completed": len(got_pages), "output_path": str(out_path), "notes": "cached"}
        except Exception:
            pass

    last_err = None
    for attempt in range(1, 4):
        try:
            res = await agent(
                prompt=build_prompt(b),
                schema=RESULT_SCHEMA,
                role=f"OCR Batch {b_id:02d} (pp. {expected_pages[0]}-{expected_pages[-1]})",
                type_name="self",
                workspace="inherit",
            )
            data = json.loads(out_path.read_text(encoding="utf-8"))
            got_pages = [p["pdf_page_number"] for p in data.get("pages", [])]
            if got_pages != expected_pages:
                raise RuntimeError(f"Expected {expected_pages}, got {got_pages}")
            log(f"Batch {b_id:02d} completed ({len(got_pages)} pp) on attempt {attempt}.")
            return res
        except Exception as e:
            last_err = str(e)
            log(f"Batch {b_id:02d} attempt {attempt} failed: {last_err}")

    raise RuntimeError(f"Batch {b_id:02d} failed after 3 attempts: {last_err}")


total_waves = (len(batches) + WAVE_SIZE - 1) // WAVE_SIZE
all_results = []
for w_idx in range(0, len(batches), WAVE_SIZE):
    wave = batches[w_idx : w_idx + WAVE_SIZE]
    wave_num = (w_idx // WAVE_SIZE) + 1
    phase(f"Vision OCR Wave {wave_num}/{total_waves} (Batches {wave[0]['batch_id']:02d}-{wave[-1]['batch_id']:02d})")
    wave_res = await parallel(wave, process_batch)
    all_results.extend(wave_res)

print(json.dumps({"total_batches": len(all_results), "total_pages": sum(r["pages_completed"] for r in all_results)}))
