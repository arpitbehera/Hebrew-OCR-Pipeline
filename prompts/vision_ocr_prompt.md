# Multimodal Hebrew Vision OCR Agent Prompt Template

Use this prompt template when dispatching parallel Vision OCR agents across batches of preprocessed 300–400 DPI page PNGs (`batch_XX_input.json`).

---

## Instructions for Batch `{batch_id}` (PDF Pages `{pdf_pages}`)

### Step 1: Read Inputs in Parallel
In your **first turn**, call `read_file` in parallel on:
1. `{input_path}` (contains the Tesseract 5.5 `tessdata_best` baseline draft, word counts, confidence scores, and adjacent-page boundary lines).
2. All preprocessed scanned page images listed in `{input_path}` (`pages[*].image_path`).

### Step 2: Visual OCR & Typographic Reconstruction Rules
Tesseract frequently misreads Hebrew niqqud (`ַ` vs `ָ`, `ֶ` vs `ֵ` vs `ְ`, `וֹ` vs `וּ`), drops `dagesh` (`ּ`) or `shin`/`sin` dots (`שׁ`/`שׂ`), misreads Hebrew maqaf (`־`) as `"` or `*`, confuses `,` vs `.`, and emits noise over illustrations.
**Visually read every line of every PNG image yourself**, using the Tesseract draft only to ensure zero skipped lines or words:

1. **Exact Hebrew Text & Niqqud (ניקוד)**:
   - Preserve **every** niqqud vowel, dagesh (`ּ`), shin dot (`שׁ`), and sin dot (`שׂ`) visibly printed on that word instance on the scan.
   - **NEVER** add niqqud where absent on the scan, and **NEVER** modernize מלא/חסר spelling.
   - Store in logical Unicode `NFC` order (`Base consonant` + combining marks; holam male = `וֹ`, shuruq = `וּ`; on consonantal `וו` as in `הוֹגווֹרטְס` / `נֶווִיל` / `קְווִידיץ'`, place the vowel on the **second** `ו`!).
   - Watch visually similar letters: `ב`/`כ`, `ד`/`ר`/`ך`, `ה`/`ח`/`ת`, `ו`/`ז`/`י`/`ן`, `ס`/`ם`, and final letters `ך ם ן ף ץ`.

2. **Punctuation, Maqaf, Dashes & Quotes**:
   - Top-aligned Hebrew maqaf joining compound words (`יום־ההולדת`, `בית־הספר`, `כל־כך`, `דו־קרב`): encode as `־` (`\u05be`).
   - End-of-line word-wrapping hyphens (rare): rejoin seamlessly without hyphen unless it is a genuine compound word (`־`).
   - Spaced dashes (`"אבל אני –"`, `– לא משנה –`): encode as en-dash `–` (`\u2013`) preserving spaces.
   - Straight double quotes `"` for dialogue and Hebrew acronyms (`בע"מ`, `ש"ח`); straight single quote `'` for nested quotes, abbreviations (`א'`), and foreign palatalization (`ג'`, `צ'`, `ז'`, `ת'`).

3. **Headers, Pagination, Paragraph Boundaries & Continuity**:
   - Record printed page numbers in `printed_page_number` and running headers in `running_header`; **exclude** running headers and page numbers from `paragraphs`.
   - On `chapter_opening` pages: set `chapter_number`, `chapter_title` (exact Hebrew title with niqqud/maqaf), `printed_page_number_visible: false`, and exclude `פרק X` / `chapter_title` / illustration noise from body `paragraphs`.
   - Inspect the **right margin** of the scan: a first-line right indent starts a new paragraph. A flush-right paragraph after a vertical blank-line gap indicates a scene break (`"scene_break_before": true`).
   - Join wrapped lines within the same paragraph with spaces (use `\n` ONLY inside poems, verses, multi-line letters, or signs).
   - Set `continues_previous_paragraph: true` iff paragraph `0` continues an unfinished paragraph from `pdf_page - 1` (flush-right at top of page without a scene break/chapter start); set `continues_on_next_page: true` iff the last paragraph continues onto `pdf_page + 1`.

4. **Typographic Annotations**:
   - Set `style` per paragraph (`"normal"`, `"letter"`, `"poem"`, `"diary_bold_italic"`, `"inscription"`, `"sign"`, `"centered"`, `"front_matter"`, `"toc"`, `"cover"`).
   - Populate `formatting_spans` (`"italic"`, `"bold"`, `"bold_italic"`, `"small_quote"`, `"english"`) for inline emphasis or embedded Latin text.
   - Populate `uncertain_passages` (`[{"text": "...", "reason": "..."}]`) **only** for genuinely illegible/ambiguous ink—never for layout notes!

### Step 3: Write & Validate `{output_path}`
Write UTF-8 JSON (unescaped Hebrew characters) matching `schemas/vision_batch.schema.json` to `{output_path}`, validate with Python (`json.loads`, exact page list in order, no `\ufffd` or `U+FB1D..FB4F`), and finish.
