#!/usr/bin/env python3
"""Regenerate the kanji / hanzi, hiragana, katakana and bopomofo character classes in readthisplz/core.py from Python's own Unicode data.

    python tools/gen_unicode_ranges.py          # print the four lines
    python tools/gen_unicode_ranges.py --write  # patch core.py in place

Unicode adds characters every year. After upgrading Python, run this, then run tests/test_unicode.py: it checks all 1.1 million code points.
"""
import pathlib, sys, unicodedata

FAMILY = {
    "HAN": ("CJK UNIFIED IDEOGRAPH", "CJK COMPATIBILITY IDEOGRAPH", "IDEOGRAPHIC NUMBER ZERO", "IDEOGRAPHIC CLOSING MARK", "CJK RADICAL", "KANGXI RADICAL", "HANGZHOU NUMERAL", "MASU MARK"),
    "HIRAGANA": ("HIRAGANA LETTER", "HIRAGANA DIGRAPH", "SMALL KANA"),
    "KATAKANA": ("KATAKANA LETTER", "KATAKANA-HIRAGANA PROLONGED", "KATAKANA PHONETIC", "HALFWIDTH KATAKANA LETTER", "HALFWIDTH KATAKANA-HIRAGANA PROLONGED", "KATAKANA DIGRAPH", "SMALL KATAKANA"),
    "BOPOMOFO": ("BOPOMOFO LETTER",),
}
ALWAYS = ("CJK RADICAL", "KANGXI RADICAL", "PROLONGED", "MASU")                 # symbols or marks that still behave as characters in running text
ITERATION = {"HAN": (0x3005, 0x303B), "HIRAGANA": (0x309D, 0x309E), "KATAKANA": (0x30FD, 0x30FE)}

def esc(cp: int) -> str: return f"\\u{cp:04x}" if cp <= 0xFFFF else f"\\U{cp:08x}"

def build(key: str):
    cps = set(ITERATION.get(key, ()))
    for cp in range(0x110000):
        if 0xD800 <= cp <= 0xDFFF: continue
        name = unicodedata.name(chr(cp), "")
        if name.startswith(FAMILY[key]) and (unicodedata.category(chr(cp))[0] in "LN" or any(a in name for a in ALWAYS)): cps.add(cp)
    runs = []
    for cp in sorted(cps):
        if runs and cp == runs[-1][1] + 1: runs[-1][1] = cp
        else: runs.append([cp, cp])
    return "".join(esc(a) if a == b else esc(a) + "-" + esc(b) for a, b in runs), len(cps)

def main():
    lines = []
    for key in FAMILY:
        value, n = build(key)
        lines.append(f'{key} = "{value}"          # generated from Python\'s Unicode data by name ({n} code points); tests re-check it against the data')
    if "--write" in sys.argv:
        core = pathlib.Path(__file__).resolve().parents[1] / "readthisplz" / "core.py"; src = core.read_text(encoding="utf-8")
        a, b = src.index("HAN = "), src.index("KANA_MARKS =")
        core.write_text(src[:a] + "\n".join(lines) + "\n" + src[b:], encoding="utf-8"); print("core.py updated")
    else: print("\n".join(lines))

if __name__ == "__main__": main()
