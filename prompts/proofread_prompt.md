# Independent Visual Proofreading Agent Prompt Template

Use this prompt template when dispatching independent section/chapter proofreading agents (`section_XX_input.json` → `section_XX_proofread.json`).

---

## Instructions for Section `{section_id}` (`{title}`, PDF Pages `{pdf_pages}`)

### Step 1: Read Transcription, Flagged Items & Original Scans
1. Read `{input_path}` (`pages` + `flagged_items`).
2. Visually inspect **every** 300-DPI scanned page PNG in `{pdf_pages}` via parallel `read_file` calls (`pages_preprocessed/page_XXX.png`).

### Step 2: Forensic Visual Verification Checklist
1. **Resolve Every `flagged_items` Entry Against the Scan**:
   - `double_vav_niqqud_order`: Fix misplaced vowels on consonantal `וו` (`הוֹגוֹורטְס` → `הוֹגווֹרטְס`, `נֶוִויל` → `נֶווִיל`, `קְוִוידיץ'` → `קְווִידיץ'`), while keeping genuine mater-lectionis + consonantal-vav words (`צוֹוחת`, `מלוּוה`, `הוֹוה`).
   - `vocalized_shin_missing_dot_check`: Verify on the scan whether `ש` has a right shin dot (`שׁ`), left sin dot (`שׂ`), or genuinely lacks a top dot in print.
   - `minority_niqqud_variant_check`: **CRITICAL** — Do NOT overwrite genuine editorial variation (full niqqud on first mention vs. reduced niqqud on subsequent mentions)! Fix **only** genuine OCR misreadings where the transcription differs from the printed ink on that specific page (`ַ` vs `ָ` vs `ִ`, `ֶ` vs `ְ` vs `ֵ`, `וֹ` vs `וּ`, missing/spurious `ּ`).
   - `quote_anomaly_check` & `final_letter_check`: Verify against the scan whether an unmatched quote or unusual word-ending is an OCR slip or printed verbatim in the source edition.
   - `special_formatting_verify`: Confirm `scene_break_before`, `letter`, `poem`, `diary_bold_italic`, `inscription`, and inline `formatting_spans`.
   - `uncertain_passage`: Ensure `uncertain_passages` contains **only** `{"text": "...", "reason": "..."}` objects for genuinely illegible ink; convert any layout notes into proper `scene_break_before` / `style` attributes.
2. **Full-Page Scan Sweep**:
   - Check every page in `{pdf_pages}` for Hebrew consonant confusions (`ב`/`כ`, `ד`/`ר`/`ך`, `ה`/`ח`/`ת`, `ו`/`ז`/`י`/`ן`, `ס`/`ם`), chapter numbers/titles, printed page numbers, and cross-page paragraph continuity (`continues_previous_paragraph` / `continues_on_next_page`).

### Step 3: Write & Validate `{output_path}`
Write UTF-8 JSON to `{output_path}` containing `"section_id"`, `"corrections_count"`, `"corrections_log"` (`[{"pdf_page_number", "before", "after", "reason"}]`), and `"pages"` (all verified page objects in exact order). Validate via Python before finishing.
