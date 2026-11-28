"""
Deep module for Hebrew Unicode normalization, niqqud cluster verification,
final/non-final consonant rules, dialogue quote state-machine validation,
and cross-page paragraph joining.
"""

from __future__ import annotations

import re
import unicodedata

# Combining marks in Hebrew block EXCEPT U+05BE (maqaf)
NIQQUD_RE = re.compile(r"[\u0591-\u05BD\u05BF-\u05C7]")
CONSONANT_ONLY_RE = re.compile(r"[^\u05D0-\u05EA\s]")

# True orphaned combining mark (not preceded by a Hebrew letter or another combining mark)
TRUE_ORPHAN_NIQQUD_RE = re.compile(r"(?:^|[^\u05D0-\u05EA\u0591-\u05C7])[\u0591-\u05BD\u05BF-\u05C7]")
CLUSTER_RE = re.compile(r"([\u05D0-\u05EA])([\u0591-\u05BD\u05BF-\u05C7]+)")
VOWEL_CODEPOINTS = set(chr(c) for c in list(range(0x05B0, 0x05BC)) + [0x05C7])

# True medial final letter (ךםןףץ followed immediately by another Hebrew consonant, NOT maqaf ־)
MEDIAL_FINAL_RE = re.compile(r"[\u05DA\u05DD\u05DF\u05E3\u05E5][\u0591-\u05BD\u05BF-\u05C7]*(?=[\u05D0-\u05EA])")

# Non-final letter (כמנפצ) at true word end (not followed by Hebrew letter, combining mark, geresh, quote, dash, or dot)
NONFINAL_END_RE = re.compile(
    r"([\u05DB\u05DE\u05E0\u05E4\u05E6])([\u0591-\u05BD\u05BF-\u05C7]*)(?=$|[^\u05D0-\u05EA\u0591-\u05C7'\"\-־–\.])"
)

DOUBLE_VAV_ANOMALY_RE = re.compile(r"ו[\u05B4\u05B9\u05BC]ו(?![\u05B0-\u05C7])")
VOCALIZED_SHIN_NO_DOT_RE = re.compile(r"ש(?=[\u05B0-\u05BB\u05C7])(?![\u05B0-\u05BC]*[\u05C1\u05C2])")
ASCII_HYPHEN_HEB_RE = re.compile(r"[\u05D0-\u05EA\u0591-\u05C7]\-[\u05D0-\u05EA]")
ACRONYM_QUOTE_RE = re.compile(r"[\u05D0-\u05EA\u0591-\u05C7\w]\"[\u05D0-\u05EA\w]")

DEFAULT_VALID_NONFINAL_STEMS = (
    "סנייפ",
    "קלינסוויפ",
    "סירופ",
    "זאפ",
    "פופ",
    "גאלופ",
    "טריפ",
    "ג'יפ",
    "אממ",
    "הממ",
    "מממ",
    "קרעכצ",
)

DEFAULT_VALID_DOUBLE_VAV_SUBSTRINGS = ("צוֹוח", "מלוּו", "להוֹוה", "הוֹוה", "מכוּון", "מגוּון")


def normalize_hebrew(text: str | None) -> str | None:
    """
    Decompose legacy Hebrew Presentation Forms (U+FB1D..U+FB4F), standardize directional
    quotes/geresh/gershayim to straight ASCII quotes for reliable search, and normalize to NFC.
    """
    if text is None or text == "":
        return text
    out = []
    for ch in text:
        cp = ord(ch)
        if 0xFB1D <= cp <= 0xFB4F:
            out.append(unicodedata.normalize("NFKD", ch))
        elif ch in ("\u201c", "\u201d", "\u201e", "\u05f4"):
            out.append('"')
        elif ch in ("\u2018", "\u2019", "\u05f3"):
            out.append("'")
        else:
            out.append(ch)
    return unicodedata.normalize("NFC", "".join(out))


def strip_niqqud(text: str) -> str:
    return NIQQUD_RE.sub("", text)


def consonantal_tokens(text: str) -> list[str]:
    clean = CONSONANT_ONLY_RE.sub(" ", strip_niqqud(text))
    return [tok for tok in clean.split() if tok]


def analyze_text_anomalies(
    text: str,
    valid_nonfinal_stems: tuple[str, ...] = DEFAULT_VALID_NONFINAL_STEMS,
    valid_double_vav: tuple[str, ...] = DEFAULT_VALID_DOUBLE_VAV_SUBSTRINGS,
) -> dict[str, list[str]]:
    """Return categorized orthographic/diacritic anomalies detected in `text`."""
    anomalies: dict[str, list[str]] = {
        "orphaned_niqqud": [],
        "multi_vowel_clusters": [],
        "ascii_hyphens_between_hebrew": [],
        "medial_final_letters": [],
        "suspicious_nonfinal_endings": [],
        "double_vav_niqqud_order": [],
        "vocalized_shin_missing_dot": [],
    }

    for m in TRUE_ORPHAN_NIQQUD_RE.finditer(text):
        anomalies["orphaned_niqqud"].append(text[max(0, m.start() - 10) : min(len(text), m.end() + 10)])

    for m in CLUSTER_RE.finditer(text):
        marks = m.group(2)
        vowels = [c for c in marks if c in VOWEL_CODEPOINTS]
        if len(vowels) > 1:
            anomalies["multi_vowel_clusters"].append(text[max(0, m.start() - 10) : min(len(text), m.end() + 10)])

    for m in ASCII_HYPHEN_HEB_RE.finditer(text):
        anomalies["ascii_hyphens_between_hebrew"].append(text[max(0, m.start() - 12) : min(len(text), m.end() + 12)])

    for m in MEDIAL_FINAL_RE.finditer(text):
        anomalies["medial_final_letters"].append(text[max(0, m.start() - 15) : min(len(text), m.end() + 15)])

    for m in NONFINAL_END_RE.finditer(text):
        ch, marks = m.group(1), m.group(2)
        if ch == "פ" and "\u05bc" in marks:
            continue
        # Exclude valid Hebrew gershayim acronyms such as בע"מ, קס"מ, תנ"ך
        if m.start() >= 2 and text[m.start() - 1] == '"' and "\u05d0" <= strip_niqqud(text[: m.start() - 1])[-1:] <= "\u05ea":
            continue
        w_m = re.search(r"[\u05D0-\u05EA\u0591-\u05BD\u05BF-\u05C7']+$", text[: m.end()])
        word = w_m.group(0) if w_m else ""
        skel = strip_niqqud(word)
        if any(skel.endswith(stem) for stem in valid_nonfinal_stems):
            continue
        anomalies["suspicious_nonfinal_endings"].append(text[max(0, m.start() - 15) : min(len(text), m.end() + 15)])

    for m in DOUBLE_VAV_ANOMALY_RE.finditer(text):
        ctx = text[max(0, m.start() - 10) : min(len(text), m.end() + 10)]
        if not any(ok in ctx for ok in valid_double_vav):
            anomalies["double_vav_niqqud_order"].append(ctx)

    for m in VOCALIZED_SHIN_NO_DOT_RE.finditer(text):
        anomalies["vocalized_shin_missing_dot"].append(text[max(0, m.start() - 10) : min(len(text), m.end() + 12)])

    return anomalies


def check_dialogue_quotes(pages: list[dict], narrative_range: tuple[int, int]) -> list[dict]:
    """
    Detect odd dialogue quotation marks while allowing standard Hebrew/English multi-paragraph
    speeches (where paragraph i opens with '\"', omits closing '\"', and paragraph i+1 opens with '\"')
    and cross-page paragraph continuations.
    """
    start_p, end_p = narrative_range
    flags = []
    for p_i, p in enumerate(pages):
        pno = p["pdf_page_number"]
        if not (start_p <= pno <= end_p):
            continue
        paras = p.get("paragraphs", [])
        for k, para in enumerate(paras):
            cleaned = ACRONYM_QUOTE_RE.sub("XX", para["text"]).strip()
            q_cnt = cleaned.count('"')
            if q_cnt % 2 == 1:
                if (k == len(paras) - 1 and p.get("continues_on_next_page")) or (
                    k == 0 and p.get("continues_previous_paragraph")
                ):
                    continue
                next_txt = None
                if k + 1 < len(paras):
                    next_txt = paras[k + 1]["text"].lstrip()
                elif (
                    p_i + 1 < len(pages)
                    and pages[p_i + 1].get("paragraphs")
                    and pages[p_i + 1].get("page_role") != "chapter_opening"
                ):
                    next_txt = pages[p_i + 1]["paragraphs"][0]["text"].lstrip()
                if cleaned.startswith('"') and not cleaned.endswith('"') and next_txt and next_txt.startswith('"'):
                    continue
                flags.append(
                    {
                        "pdf_page": pno,
                        "para_idx": k,
                        "quote_count": q_cnt,
                        "preview": para["text"][:80],
                    }
                )
    return flags


def join_cross_page_text(prev_text: str, next_text: str) -> str:
    """Join two halves of a paragraph split across a printed page break."""
    prev_s = prev_text.rstrip()
    next_s = next_text.lstrip()
    if not prev_s:
        return next_s
    if not next_s:
        return prev_s
    if prev_s.endswith("\u05be"):
        return prev_s + next_s
    if (
        prev_s.endswith("-")
        and len(prev_s) >= 2
        and "\u05d0" <= prev_s[-2] <= "\u05ea"
        and "\u05d0" <= next_s[0] <= "\u05ea"
    ):
        return prev_s[:-1] + "\u05be" + next_s
    return prev_s + " " + next_s
