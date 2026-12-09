import importlib.util, json, os, pathlib, re, subprocess, sys, tempfile, unicodedata, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
os.environ["PYTHONPATH"] = str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")
CMD = [sys.executable, "-m", "readthisplz"]
spec = importlib.util.spec_from_file_location("rrcore_u", ROOT / "readthisplz" / "core.py"); C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)
CODEPOINTS = [cp for cp in range(0x110000) if not (0xD800 <= cp <= 0xDFFF)]
FAMILY = ("CJK UNIFIED IDEOGRAPH", "CJK COMPATIBILITY IDEOGRAPH", "HIRAGANA LETTER", "HIRAGANA ITERATION", "KATAKANA LETTER", "KATAKANA ITERATION", "HALFWIDTH KATAKANA LETTER",
          "BOPOMOFO LETTER", "IDEOGRAPHIC ITERATION", "IDEOGRAPHIC NUMBER ZERO", "IDEOGRAPHIC CLOSING MARK", "KATAKANA-HIRAGANA PROLONGED", "SMALL KANA", "KANA LETTER", "CJK RADICAL", "KANGXI RADICAL",
          "KATAKANA PHONETIC", "SMALL KATAKANA", "HALFWIDTH KATAKANA-HIRAGANA PROLONGED")

class U(unittest.TestCase):
    def test_every_kanji_hanzi_kana_bopomofo_and_radical_code_point_is_a_reading_unit(self):
        rx = re.compile(f"[{C.CJK}]"); fam = [cp for cp in CODEPOINTS if unicodedata.name(chr(cp), "").startswith(FAMILY)]
        missed = [f"U+{cp:04X} {unicodedata.name(chr(cp))}" for cp in fam if not rx.match(chr(cp))]
        self.assertGreater(len(fam), 90000)                                                   # the whole family was really scanned
        self.assertEqual(missed, [], f"{len(missed)} of {len(fam)} not covered, first: {missed[:3]}")

    def test_the_punctuation_class_swallows_no_letter_and_no_digit(self):
        rx = re.compile(f"[{C.CJK_PUNCT}]"); inside = [cp for cp in CODEPOINTS if rx.match(chr(cp))]
        self.assertGreater(len(inside), 100)
        bad = [f"U+{cp:04X}" for cp in inside if unicodedata.category(chr(cp)).startswith(("L", "N"))]
        self.assertEqual(bad, [], bad[:5])                                                    # a letter or digit must never be thrown away as punctuation
        self.assertEqual(C.units("、。〃「」『』【】〔〕・，．！？；：（）［］｛｝～"), [])        # none of these is a word

    def test_no_letter_or_number_of_any_script_can_produce_an_empty_quote(self):
        # the hard invariant: a quote made of letters or numbers must never squash to nothing, because nothing is a substring of everything
        empty = [f"U+{cp:04X} {unicodedata.name(chr(cp), '?')}" for cp in CODEPOINTS if unicodedata.category(chr(cp)).startswith(("L", "N")) and not C.squash(chr(cp) * 3)]
        self.assertEqual(empty, [], f"{len(empty)} letters or numbers vanish, first: {empty[:3]}")

    def test_cjk_family_characters_never_merge_into_one_unit(self):
        fam = [cp for cp in CODEPOINTS if unicodedata.name(chr(cp), "").startswith(FAMILY)]
        merged = [f"U+{cp:04X}" for cp in fam[::7] if C.ulen(chr(cp) * 5) != 5 and unicodedata.normalize("NFC", chr(cp) * 5) == chr(cp) * 5]
        self.assertEqual(merged, [], merged[:5])

    def test_rare_kanji_particles_and_marks_count_correctly(self):
        self.assertEqual(C.ulen("𠮷𩸽𠮷𩸽𠮷"), 5)                                           # extension-B kanji, one unit each (was one unit for the whole run)
        self.assertEqual(C.units("人々"), ["人", "々"]); self.assertEqual(C.ulen("コーヒー"), 4); self.assertEqual(C.ulen("ジョン・スミス"), 6)          # iteration mark, prolonged sound mark, middle dot
        self.assertEqual(C.ulen("ㄅㄆㄇㄈ"), 4); self.assertEqual(C.ulen("ｱｲｳｴｵ"), 5)                                                       # bopomofo, half-width katakana
        self.assertEqual(C.ulen("hello world 世界"), 4)                                                                                     # mixed text

    def test_script_report_gives_kanji_hiragana_and_katakana_shares(self):
        ja = "私は日本語を勉強しています。カタカナもひらがなも漢字も使います。" * 5; line = C.script_detail(ja)
        self.assertTrue(line.startswith("Japanese (kanji ")); 
        m = re.search(r"kanji (\d+)%, hiragana (\d+)%, katakana (\d+)%", line); self.assertIsNotNone(m, line); k, h, kt = map(int, m.groups())
        self.assertGreater(h, k); self.assertGreater(k, kt); self.assertGreater(kt, 0); self.assertAlmostEqual(k + h + kt, 100, delta=3)
        self.assertTrue(C.script_detail("한국어 문장입니다 " * 10).startswith("Korean (hangul "))

    def test_chinese_form_is_reported_and_the_no_conversion_limit_is_stated(self):
        simp = "我们这个国学说时来为会发现问题让产业动长门东车书马鸟鱼机关实进无点开间见" * 4; trad = "我們這個國學說時來為會發現問題讓產業動長門東車書馬鳥魚機關實進無點開間見" * 4
        self.assertIn("simplified", C.script_detail(simp)); self.assertIn("traditional", C.script_detail(trad)); self.assertIn("mixed", C.script_detail(simp + trad))
        self.assertIn("not converted", C.script_detail(simp))

    def test_invisible_characters_are_removed_and_reported_and_do_not_break_quotes(self):
        d = pathlib.Path(tempfile.mkdtemp()); env = {**os.environ, "RR_CACHE": str(d / "c")}
        body = " ".join(f"p{i}" for i in range(300)) + " the infra­structure plan is non​-bypassable by﻿ design today‎ and tomorrow"
        (d / "i.txt").write_text(body, encoding="utf-8"); r = subprocess.run([*CMD, "extract", str(d / "i.txt")], capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertIn("removed 4 invisible characters", r.stdout)
        h = pathlib.Path(env["RR_CACHE"]) / [l for l in r.stdout.splitlines() if l.startswith("work dir:")][0].split("work dir:")[1].strip().replace(chr(92), "/").split("/")[-1]
        txt = (h / "chunks" / "c001.txt").read_text(encoding="utf-8"); self.assertNotIn("­", txt); self.assertNotIn("​", txt); self.assertIn("infrastructure", txt)
        m = subprocess.run([*CMD, "mark", str(h), "c001", "--quote", "the infrastructure plan is non-bypassable by design today", "--gist", "invisible marks must not matter"], capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(m.returncode, 0, m.stderr)

    def test_decomposed_hangul_and_accents_are_composed_and_still_match(self):
        self.assertEqual(unicodedata.normalize("NFC", C.strip_invisible("한")), "한")                          # jamo -> one syllable
        self.assertEqual(C.squash("école"), C.squash("école")); self.assertEqual(C.squash("ｱｲｳｴｵｶｷｸｹｺｻｼ"), C.squash("アイウエオカキクケコサシ")); self.assertEqual(C.squash("ＡＢＣ１２３"), C.squash("abc123"))

    def test_a_kana_with_a_separate_voicing_mark_is_one_unit_not_two(self):
        self.assertEqual(C.ulen("か\u3099"), 1); self.assertEqual(C.ulen("は\u309a"), 1); self.assertEqual(C.ulen("か\u3099き\u3099く\u3099"), 3); self.assertEqual(C.units("か\u3099"), ["が"])       # PDFs often store が as か + a combining mark

    def test_a_kanji_variation_selector_does_not_change_a_quote(self):
        self.assertEqual(C.squash("葛\U000e0100城"), C.squash("葛城")); self.assertEqual(C.squash("辻\ufe00"), C.squash("辻"))                               # the selector picks a glyph shape, it is not a different word

    def test_private_use_glyphs_are_reported(self):
        d = pathlib.Path(tempfile.mkdtemp()); env = {**os.environ, "RR_CACHE": str(d / "c")}
        (d / "p.txt").write_text(" ".join(f"w{i}" for i in range(300)) + " " + "" * 30, encoding="utf-8")
        r = subprocess.run([*CMD, "extract", str(d / "p.txt")], capture_output=True, text=True, encoding="utf-8", env=env); self.assertIn("private-use characters", r.stdout)

if __name__ == "__main__": unittest.main()
