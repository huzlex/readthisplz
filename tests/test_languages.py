try: from tests.helpers import cli
except ImportError: from helpers import cli
import json, os, pathlib, subprocess, sys, tempfile, unittest, zipfile
ROOT = pathlib.Path(__file__).resolve().parents[1]
os.environ["PYTHONPATH"] = str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")
CMD = [sys.executable, "-m", "readthisplz"]

def zh(n): return "".join(f"第{i}节介绍了方法{i}与实验结果，准确率提高了{i * 3}％，该方法在多个公开数据集上均取得了稳定而显著的提升。" for i in range(1, n + 1))
def ja(n): return "".join(f"第{i}章では手法{i}と結果を説明し、精度は{i * 3}％向上したことを示したうえで、今後の課題についても詳しく議論している。" for i in range(1, n + 1))
def ko(n): return " ".join(f"제{i}장에서는 방법 {i}과 결과를 설명하며 정확도가 {i * 3}% 향상되었다." for i in range(1, n + 1))

class L(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp()); self.env = {**os.environ, "RR_CACHE": str(self.d / "cache")}
    def rr(self, *a): return cli([*a], env=self.env)
    def read(self, name, text):
        f = self.d / name; f.write_text(text, encoding="utf-8"); r = self.rr("extract", str(f)); self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        h = pathlib.Path(self.env["RR_CACHE"]) / [l for l in r.stdout.splitlines() if l.startswith("work dir:")][0].split("work dir:")[1].strip().replace(chr(92), "/").split("/")[-1]
        return r.stdout, h, json.loads((h / "ledger.json").read_text())
    def chunk(self, h, cid="c001"): return (h / "chunks" / f"{cid}.txt").read_text(encoding="utf-8")
    def mark(self, h, cid, quote, gist="这一段已经读完并且做了标记确认"): return self.rr("mark", str(h), cid, "--quote", quote, "--gist", gist)

    def test_chinese_without_spaces_is_chunked_by_characters_not_as_one_word(self):
        out, h, led = self.read("zh.txt", zh(150)); text_chunks = [c for c in led["chunks"] if c["id"].startswith("c")]
        self.assertGreaterEqual(len(text_chunks), 3); self.assertTrue(all(c["words"] <= 920 for c in text_chunks))      # was ONE chunk before: a whole page counted as a single word
        self.assertIn("script: Chinese", out); self.assertEqual(led["script"], "Chinese")

    def test_japanese_and_korean_are_detected_and_chunked(self):
        o1, h1, l1 = self.read("ja.txt", ja(150)); self.assertIn("script: Japanese", o1); self.assertGreaterEqual(len(l1["chunks"]), 3)
        o2, h2, l2 = self.read("ko.txt", ko(300)); self.assertIn("script: Korean", o2); self.assertGreaterEqual(len(l2["chunks"]), 2); self.assertNotIn("each character counts", o2)      # Korean has spaces

    def test_a_true_tail_quote_is_accepted_in_each_language_and_a_head_quote_is_refused(self):
        for name, text in (("zh.txt", zh(120)), ("ja.txt", ja(120)), ("ko.txt", ko(100))):
            out, h, led = self.read(name, text); t = self.chunk(h).replace("\n", ""); gist = "这一段已经读完并且做了标记确认" if name != "ko.txt" else "이 구간은 읽고 표시를 마쳤다 확인함"
            head = t[:30] if name != "ko.txt" else " ".join(t.split()[:8]); tail = t[-30:] if name != "ko.txt" else " ".join(t.split()[-8:])
            self.assertNotEqual(self.mark(h, "c001", head, gist).returncode, 0, name); r = self.mark(h, "c001", tail, gist); self.assertEqual(r.returncode, 0, name + r.stderr)

    def test_the_refusal_names_characters_and_offers_a_clean_phrase_for_chinese(self):
        out, h, led = self.read("zh.txt", zh(120)); r = self.mark(h, "c001", self.chunk(h)[:30])
        self.assertIn("the last third is characters", r.stderr); self.assertIn("A clean phrase you can quote:", r.stderr)
        phrase = r.stderr.split('A clean phrase you can quote: "')[1].split('"')[0]; self.assertEqual(len(phrase), 12); self.assertEqual(self.mark(h, "c001", phrase).returncode, 0)

    def test_an_empty_or_symbol_only_quote_can_never_match_anything(self):                  # the hole: stripping non-ASCII left CJK quotes EMPTY, and '' is in every string
        out, h, led = self.read("zh.txt", zh(120))
        for bad in ("。。。，，，；；；！！！？？？", "———————————", "，，，，，，，，，，，，"):
            r = self.mark(h, "c001", bad); self.assertNotEqual(r.returncode, 0); self.assertTrue("too few letters" in r.stderr or "quote under" in r.stderr, r.stderr)
        r = self.mark(h, "c001", "— — — — — — — — — —"); self.assertNotEqual(r.returncode, 0); self.assertIn("too few letters or digits", r.stderr)      # long enough to pass the length rule, still no letters
        r = self.mark(h, "c001", "这段话完全不在原文里面出现过的内容"); self.assertNotEqual(r.returncode, 0); self.assertIn("not from the LAST THIRD", r.stderr)    # invented CJK text is refused, not matched

    def test_cjk_quote_needs_12_characters_and_korean_needs_6_words(self):
        out, h, led = self.read("zh.txt", zh(120)); r = self.mark(h, "c001", self.chunk(h).replace("\n", "")[-8:]); self.assertNotEqual(r.returncode, 0); self.assertIn("under 12 characters", r.stderr)
        o2, h2, l2 = self.read("ko.txt", ko(100)); r2 = self.mark(h2, "c001", " ".join(self.chunk(h2).split()[-3:]), "이 구간은 읽고 표시를 마쳤다 확인함"); self.assertIn("under 6 words", r2.stderr)

    def test_spacing_and_width_differences_from_pdf_extraction_do_not_refuse_a_true_quote(self):
        out, h, led = self.read("ko.txt", ko(100)); tail = " ".join(self.chunk(h).split()[-8:]); spaced = " ".join(tail.replace(" ", ""))        # every character separated: PDF justification artifacts
        self.assertEqual(self.mark(h, "c001", spaced, "이 구간은 읽고 표시를 마쳤다 확인함").returncode, 0)
        o2, h2, l2 = self.read("zh.txt", zh(100)); t = self.chunk(h2).replace("\n", ""); fullwidth = t[-30:].replace("3", "３").replace("6", "６"); self.assertEqual(self.mark(h2, "c001", fullwidth).returncode, 0)

    def test_math_italic_letters_match_their_plain_forms(self):
        body = " ".join(f"p{i}" for i in range(300)) + " the threshold 𝜏 and the set R𝑜,ℎ define the rule 𝑟 ∈ R𝑜,ℎ for every request here"
        out, h, led = self.read("m.txt", body); r = self.rr("mark", str(h), "c001", "--quote", "the threshold τ and the set Ro,h define the rule r", "--gist", "plain letters match italic ones")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_verify_compares_numbers_across_full_width_and_ascii_digits(self):
        out, h, led = self.read("zh.txt", zh(120)); t = self.chunk(h)
        for c in led["chunks"]:
            tail = (h / "chunks" / f"{c['id']}.txt").read_text(encoding="utf-8").replace("\n", "")[-40:]; self.assertEqual(self.mark(h, c["id"], tail).returncode, 0)
        n = self.d / "n.md"; n.write_text("第10节的准确率提高了30%（c001）。\n", encoding="utf-8")          # the source says 30％ with a FULL-WIDTH percent sign
        self.assertEqual(self.rr("verify", str(h), str(n)).returncode, 0, self.rr("verify", str(h), str(n)).stdout)
        n.write_text("第10节的准确率提高了7777%（c001）。\n", encoding="utf-8"); bad = self.rr("verify", str(h), str(n)); self.assertNotEqual(bad.returncode, 0); self.assertIn("7777", bad.stdout)      # a number glued to Chinese characters is still checked

    def test_full_width_digits_in_the_source_match_ascii_digits_in_the_notes(self):
        body = zh(40) + "实验表明准确率增长了４２％，样本量达到１２５０个。" + zh(2)
        out, h, led = self.read("fw.txt", body)
        for c in led["chunks"]: self.assertEqual(self.mark(h, c["id"], (h / "chunks" / f"{c['id']}.txt").read_text(encoding="utf-8").replace("\n", "")[-40:]).returncode, 0)
        cid = [c["id"] for c in led["chunks"] if "４２" in (h / "chunks" / f"{c['id']}.txt").read_text(encoding="utf-8")][0]
        n = self.d / "fw.md"; n.write_text(f"准确率增长了42%，样本量为1,250（{cid}）。\n", encoding="utf-8"); r = self.rr("verify", str(h), str(n)); self.assertEqual(r.returncode, 0, r.stdout)
        n.write_text(f"准确率增长了43%（{cid}）。\n", encoding="utf-8"); self.assertNotEqual(self.rr("verify", str(h), str(n)).returncode, 0)

    def test_floors_count_characters_for_chinese(self):
        ok = self.d / "ok.txt"; ok.write_text(zh(3), encoding="utf-8"); self.assertEqual(self.rr("extract", str(ok)).returncode, 0)          # ~100 characters is enough for a page
        no = self.d / "no.txt"; no.write_text("人工智能很有用。", encoding="utf-8"); r = self.rr("extract", str(no)); self.assertNotEqual(r.returncode, 0); self.assertIn("under 40", r.stderr)

    def test_keywords_and_recall_work_in_chinese_korean_and_russian(self):
        out, h, led = self.read("zh.txt", zh(120))
        for c in led["chunks"]:
            tail = (h / "chunks" / f"{c['id']}.txt").read_text(encoding="utf-8").replace("\n", "")[-40:]; self.mark(h, c["id"], tail)
        v = self.rr("vault", str(h), str(self.d / "vault")); self.assertEqual(v.returncode, 0, v.stderr); names = [p.stem for p in (self.d / "vault" / "Keywords").iterdir()]
        self.assertTrue(any("准确" in n or "方法" in n or "实验" in n for n in names), names)
        rec = self.rr("recall", "准确率"); self.assertIn("quote:", rec.stdout); self.assertNotIn("NO MATCH", rec.stdout)
        ru = " ".join("Метод показал точность выше базового уровня в эксперименте номер %d, это подтверждает результат." % i for i in range(200)); o3, h3, l3 = self.read("ru.txt", ru)
        for c in l3["chunks"]: self.mark(h3, c["id"], " ".join(self.chunk(h3, c["id"]).split()[-8:]), "русский текст прочитан и отмечен")
        self.assertEqual(self.rr("vault", str(h3), str(self.d / "v2")).returncode, 0); self.assertTrue(any("точност" in p.stem for p in (self.d / "v2" / "Keywords").iterdir()))

    def test_docx_and_html_in_chinese_are_read(self):
        W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        with zipfile.ZipFile(self.d / "c.docx", "w") as z: z.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>{zh(80)}</w:t></w:r></w:p></w:body></w:document>')
        r = self.rr("extract", str(self.d / "c.docx")); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("script: Chinese", r.stdout)
        (self.d / "c.html").write_text(f"<html><head><title>人工智能综述</title></head><body><article><p>{zh(80)}</p></article></body></html>", encoding="utf-8")
        r2 = self.rr("extract", str(self.d / "c.html")); self.assertEqual(r2.returncode, 0, r2.stderr); self.assertIn("script: Chinese", r2.stdout)

if __name__ == "__main__": unittest.main()
