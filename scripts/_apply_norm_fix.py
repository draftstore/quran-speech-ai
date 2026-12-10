from pathlib import Path

p = Path("src/recitation_evaluator.py")
src = p.read_text(encoding="utf-8")

old_norm = """def normalize_arabic(text: str) -> str:
    if not text:
        return ""
    s = strip_diacritics(text)
    s = s.replace("\\u0670", "\\u0627").replace("\\u0671", "\\u0627").replace("\\u0640", "")
    s = s.replace("\\u0623", "\\u0627").replace("\\u0625", "\\u0627").replace("\\u0622", "\\u0627")
    s = s.replace("\\u0649", "\\u064a").replace("\\u0624", "\\u0648").replace("\\u0626", "\\u064a").replace("\\u0629", "\\u0647")
    s = NON_ARABIC_LETTERS_RE.sub(" ", s)
    tokens = [UTHMANI_IMLAI_MAP.get(tok, tok) for tok in s.split() if tok]
    return " ".join(tokens).strip()"""

new_norm = """def normalize_arabic(text: str) -> str:
    if not text:
        return ""
    norm_nfc = unicodedata.normalize("NFC", text)
    # Preserve Alef Wasla (U+0671) and Dagger Alef (U+0670) as Alef (U+0627) before diacritic stripping
    s = norm_nfc.replace("\\u0671", "\\u0627").replace("\\u0670", "\\u0627").replace("\\u0640", "")
    s = ARABIC_DIACRITICS_RE.sub("", s)
    s = s.replace("\\u0623", "\\u0627").replace("\\u0625", "\\u0627").replace("\\u0622", "\\u0627")
    s = s.replace("\\u0649", "\\u064a").replace("\\u0624", "\\u0648").replace("\\u0626", "\\u064a").replace("\\u0629", "\\u0647")
    s = NON_ARABIC_LETTERS_RE.sub(" ", s)
    tokens = [UTHMANI_IMLAI_MAP.get(tok, tok) for tok in s.split() if tok]
    return " ".join(tokens).strip()"""

assert old_norm in src, "Target normalize_arabic block not found"
p.write_text(src.replace(old_norm, new_norm, 1), encoding="utf-8")
print("Updated normalize_arabic successfully.")
