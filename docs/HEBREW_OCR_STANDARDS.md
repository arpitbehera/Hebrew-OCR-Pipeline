# Hebrew OCR, Unicode & Typographic Standards

Every stage of this pipeline enforces strict Unicode, orthographic, and typographic rules tailored to printed Modern and Classical Hebrew books with partial or full vocalization (ניקוד).

---

## 1. Logical Order & Canonical Unicode Normalization (`NFC`)

- **Logical Order Only**: All Hebrew strings MUST be stored in logical reading order (first pronounced letter at index `0`), never visual left-to-right reversed order.
- **No Presentation Forms (`U+FB1D`–`U+FB4F`)**: Legacy precomposed codepoints in the Alphabetic Presentation Forms block (such as `בּ` `U+FB31`, `שׁ` `U+FB2A`, `שׂ` `U+FB2B`, `וֹ` `U+FB4B`, `וּ` `U+FB35`) break plain-text search and dictionary lookup. Decompose **only** `U+FB1D..U+FB4F` via `NFKD`, then normalize the entire string to **Unicode `NFC`**.
- **Canonical Combining Class Ordering**: Under Unicode `NFC`, combining marks on a Hebrew base consonant (`U+05D0`–`U+05EA`) are deterministically ordered by Canonical Combining Class (CCC):
  1. Base letter (`U+05D0`–`U+05EA`)
  2. Shva / Hataf / Vowel niqqud (`U+05B0`–`U+05BB`, `U+05C7`, CCC 10–20)
  3. Dagesh / Mapiq / Shuruq (`U+05BC`, CCC 21)
  4. Shin dot (`U+05C1`, CCC 24) or Sin dot (`U+05C2`, CCC 25)
  - For **holam male**, always encode `וֹ` (`\u05d5\u05b9`: vav + holam).
  - For **shuruq**, always encode `וּ` (`\u05d5\u05bc`: vav + dagesh).
  - Never allow two vowel marks (`U+05B0`–`U+05BB`, `U+05C7`) on the same consonant, and never allow an orphaned combining mark after whitespace or punctuation.

---

## 2. Niqqud (ניקוד) Fidelity Rules

1. **Preserve Every Printed Mark**: Distinguish carefully on 300-DPI scans between visually similar marks:
   - **Patah (`ַ` `U+05B7`, horizontal bar)** vs. **Qamas (`ָ` `U+05B8`, T-shape)**
   - **Tsere (`ֵ` `U+05B5`, two horizontal dots `..`)** vs. **Segol (`ֶ` `U+05B6`, three triangle dots `∵`)** vs. **Shva (`ְ` `U+05B0`, two vertical dots `:`)** vs. **Hataf-Segol (`ֱ` `U+05B1`, five dots `:∵`)** / **Hataf-Patah (`ֲ` `U+05B2`, `:-`)** / **Hataf-Qamas (`ֳ` `U+05B3`, `:T`)**
   - **Hiriq (`ִ` `U+05B4`, single bottom dot)** vs. stray scan speckle (verify alignment directly beneath letter stem)
   - **Holam (`וֹ` top dot)** vs. **Shuruq (`וּ` middle dot inside vav)**
   - **Dagesh (`ּ` `U+05BC` middle dot inside `בגדהוזטיכלמנספצקרשת`)**
   - **Shin dot (`שׁ` right-top)** vs. **Sin dot (`שׂ` left-top)**
2. **Never Invent Niqqud**: Do NOT vocalize unvocalized words.
3. **Respect Editorial Partial-Vocalization Conventions**:
   - Israeli publishers frequently print **full niqqud on the first mention** of a foreign proper noun (e.g., `וֶרְנוֹן דַרְסְלִי`, `פֶּטוּנְיָה`, `גְרֵיינְגֶ'ר`) and **reduced "reminder" niqqud** on subsequent mentions (`וֶרנון`, `פֶּטוּניה`, `גרֵיינגֶ'ר`), alongside intermittent disambiguating niqqud on Hebrew homographs (`מִשמע`, `שָׂם`, `לוּ`, `בַּבית`).
   - Never overwrite genuine reduced/full source variants to force artificial uniformity across the book—only correct genuine OCR misreadings where the transcription disagrees with the ink on **that specific page**.
4. **Watch Double-Vav (`וו`) & Double-Yod (`יי`) Placement**:
   - In consonantal `/w/` or `/v/` spelled `וו` before a vowel (e.g., `הוֹגווֹרטְס`, `נֶווִיל`, `קְווִידיץ'`, `ווִיזְלי`), the vowel belongs on the **second** `ו` (`ווֹ`, `ווִ`), whereas in words where the first `ו` is a vowel mater lectionis followed by consonantal `ו` (e.g., `צוֹוחת`, `מלוּוה`, `הוֹוה`), it belongs on the **first** `ו`. Our audit module automatically flags `ו[\u05B4\u05B9\u05BC]ו` for visual verification.

---

## 3. Hebrew Consonant & Final-Letter Confusions to Guard Against

Pay special visual attention to classic Hebrew OCR confusion pairs:
- `ב` (bet) vs. `כ` (kaf)
- `ד` (dalet — right overhang corner) vs. `ר` (resh — rounded corner) vs. `ך` (final kaf — descends below baseline)
- `ה` (he — left gap) vs. `ח` (het — closed top) vs. `ת` (tav — left foot)
- `ו` (vav) vs. `ז` (zayin — top overhang) vs. `י` (yod — short) vs. `ן` (final nun — long descender)
- `ס` (samekh — rounded) vs. `ם` (final mem — square bottom corners)
- `ע` (ayin) vs. `צ` (tsadi) vs. `ץ` (final tsadi)
- **Final vs. Non-Final Letters (`ך ם ן ף ץ` vs. `כ מ נ פ צ`)**:
  - Medial final letters inside a word are almost always OCR errors (note: compounds joined by maqaf `יום־הולדת` are *two* orthographic words, so `ם` before `־` is valid!).
  - Word-final non-final letters (`כ מ נ פ צ`) are valid **only** in:
    1. Foreign names/loanwords ending in `/p/` (`סנֵייפ` / `סְנֵייפּ`, `קלינְסוויפ`, `סירוֹפ`, `ג'יפּ`),
    2. Acronyms with gershayim (`בע"מ`, `קס"מ`),
    3. Interrupted/stuttered speech (`"מ– מה אמרת?"`, `אני כ– כתבתי`),
    4. Vocalized/onomatopoeic interjections (`אממ`, `קרעכצ`).

---

## 4. Punctuation, Hyphens, Maqaf, Dashes & Quotes

- **Hebrew Maqaf (`־` `U+05BE`)**: Top-aligned horizontal bar joining Hebrew compound words without spaces (`בית־הספר`, `יום־ההולדת`, `כל־כך`, `אי־פעם`, `דו־קרב`, `בר־הלל`). Encode consistently as `U+05BE`, never `"`, `*`, or ASCII `-`.
- **Line-Wrap Hyphens**: If a word at the left margin of a printed line was hyphenated solely due to line wrapping, rejoin the word seamlessly without a hyphen (unless it is a genuine maqaf compound, in which case retain `־`).
- **Spaced En-Dash (`–` `U+2013`)**: Used for parenthetical clauses and interrupted dialogue (`"אבל אני –"`, `הוא ידע – או חשב שידע – את האמת`). Preserve spaces as printed.
- **Quotation Marks, Geresh & Gershayim**:
  - Use standard straight double quotes `"` (`U+0022`) for dialogue and Hebrew acronyms (`בע"מ`, `ש"ח`, `דו"ח`) and straight single quote `'` (`U+0027`) for nested quotes (`'בבקשה'`), abbreviations (`א'`), and foreign consonant diacritics (`ג'`, `צ'`, `ז'`, `ת'`). Straight quotes ensure 100% searchability and avoid RTL directional quote-flipping bugs across e-readers!
  - **Multi-Paragraph Speeches**: When a single speaker's dialogue spans multiple consecutive paragraphs, Hebrew convention opens every paragraph with `"` and omits the closing `"` until the final paragraph of that speech. Preserve this exact punctuation.

---

## 5. Bidirectional (BiDi) Text

- Wrap multi-character Latin/English runs (`Daily Mail`, URLs, English signs/spells) inside explicit LTR isolation (`<bdi dir="ltr" lang="en">...</bdi>` in EPUB/AZW3 and `#text(dir: ltr, lang: "en")[...]` in Typst PDF) so trailing Hebrew punctuation (periods, commas, closing quotes) never jumps to the wrong side of the line.
