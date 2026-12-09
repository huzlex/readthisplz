import json, pathlib, zipfile, os
try: from tests.helpers import Case, cli
except ImportError: from helpers import Case, cli
try: from tests.test_elements import make_pdf, PAGES
except ImportError: from test_elements import make_pdf, PAGES

HEAD = ("The invoice reconciliation pipeline processes 4812 ledger entries every night. Auditors compare each ledger entry against the settlement file "
        "and flag mismatches above the tolerance threshold. ")
MID = "Exceptions route to the escalation queue where analysts approve corrections within 36 hours. " * 3
TAIL = "Finally the archive service compresses processed batches and stores them for seven years of retention."
FILL = " ".join(f"fill{i}" for i in range(200))
TEXT = "Ledger Pipeline Report\n\n" + HEAD + FILL + " " + MID + FILL + " " + TAIL + "\n"
QUOTE = "compresses processed batches and stores them for seven years of retention"

class GistProof(Case):
    def setUp(self):
        super().setUp(); self.env = {**os.environ, "RR_CACHE": str(self.cache), "RR_GIST_CHECK": "on"}
        self.h = self.workdir(cli(["extract", self.doc("ledger.txt", TEXT)], env=self.env))
    def mark(self, gist, quote=QUOTE, env=None): return cli(["mark", self.h, "c001", "--quote", quote, "--gist", gist], env=env or self.env)

    def test_a_generic_gist_is_refused_and_the_reply_names_terms_of_the_chunk(self):
        r = self.mark("this chunk is about widgets and other things")
        self.assertEqual(r.returncode, 1); self.assertIn("gist is not about this chunk", r.stderr); self.assertIn("for example: ledger", r.stderr)

    def test_a_gist_built_only_from_the_quote_is_refused(self):
        r = self.mark("compresses processed batches stores them seven years retention archive service")
        self.assertEqual(r.returncode, 1); self.assertIn("0 from the body", r.stderr)

    def test_a_gist_with_body_terms_is_accepted(self):
        r = self.mark("The pipeline reconciles 4812 ledger entries nightly, flags mismatches and escalates exceptions to analysts")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_numbers_from_the_body_count_as_terms(self):
        r = self.mark("Nightly run of 4812 entries and 36 hours to approve corrections for the ledger")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_stop_words_do_not_count(self):
        r = self.mark("this that with from have there their about which would these those")
        self.assertEqual(r.returncode, 1); self.assertIn("shares 0 term(s)", r.stderr)

    def test_two_shared_terms_are_not_enough(self):
        r = self.mark("something about ledger entries without any more detail here")
        self.assertEqual(r.returncode, 1); self.assertIn("needs 3 and 2", r.stderr)

    def test_the_check_can_be_switched_off_on_purpose(self):
        self.assertEqual(self.mark("this chunk is about widgets and other things", env={**self.env, "RR_GIST_CHECK": "off"}).returncode, 0)

    def test_mark_batch_saves_good_entries_and_names_the_bad_gist(self):
        items = [{"id": "c001", "quote": QUOTE, "gist": "generic words about nothing in particular here"}]
        r = cli(["mark-batch", self.h, "-"], env=self.env, input=json.dumps(items))
        self.assertEqual(r.returncode, 1); self.assertIn("c001: gist is not about this chunk", r.stderr)

ECHO = ("Archive service keeps copies. The api key log run set which their these those would. " + " ".join(f"echo{i}" for i in range(150)) +
        " Nightly jobs run. " + " ".join(f"echo{i}" for i in range(150, 300)) + " Finally the archive service compresses processed batches and stores them for seven years of retention.")

class GistTermRules(Case):
    def setUp(self):
        super().setUp(); self.env = {**os.environ, "RR_CACHE": str(self.cache), "RR_GIST_CHECK": "on"}
        self.h = self.workdir(cli(["extract", self.doc("echo.txt", "Echo Report Title\n\n" + ECHO)], env=self.env))
    def mark(self, gist, quote=QUOTE): return cli(["mark", self.h, "c001", "--quote", quote, "--gist", gist], env=self.env)

    def test_terms_that_are_also_in_the_quote_do_not_count_as_body_terms(self):
        r = self.mark("archive service compresses processed batches stores", quote="archive service compresses processed batches and stores them for seven years")
        self.assertEqual(r.returncode, 1); self.assertIn("0 from the body", r.stderr)

    def test_long_stop_words_that_the_chunk_contains_do_not_count(self):
        r = self.mark("which their these those would nightly jobs"); self.assertEqual(r.returncode, 1)

    def test_words_under_four_letters_do_not_count(self):
        r = self.mark("api key log run set nightly jobs"); self.assertEqual(r.returncode, 1)

class GistProofChinese(Case):
    def test_generic_chinese_gist_refused_and_specific_one_accepted(self):
        head = "公司的库存管理系统每天处理四千八百份订单并核对仓库记录，管理员会检查每一条异常的出库单据。"
        txt = "库存报告\n\n" + (head + "补充说明" * 40) * 3 + "最后系统把所有处理完毕的批次压缩后保存七年以备审计查阅。"
        env = {**os.environ, "RR_CACHE": str(self.cache), "RR_GIST_CHECK": "on"}
        h = self.workdir(cli(["extract", self.doc("zh.txt", txt)], env=env)); q = "最后系统把所有处理完毕的批次压缩后保存七年以备审计查阅"
        bad = cli(["mark", h, "c001", "--quote", q, "--gist", "这一段是关于一些东西的说明内容而已"], env=env)
        self.assertEqual(bad.returncode, 1); self.assertIn("gist is not about this chunk", bad.stderr)
        good = cli(["mark", h, "c001", "--quote", q, "--gist", "库存管理系统每天处理订单并核对仓库记录，管理员检查异常出库单据"], env=env)
        self.assertEqual(good.returncode, 0, good.stderr)

class GistChineseThreshold(Case):
    def test_three_shared_character_pairs_are_not_enough_for_chinese(self):
        head = "库存管理系统每天处理四千八百份订单并核对仓库记录。" ; txt = "库存报告\n\n" + (head + "补充说明" * 40) * 3 + "最后系统把所有处理完毕的批次压缩后保存七年以备审计查阅。"
        env = {**os.environ, "RR_CACHE": str(self.cache), "RR_GIST_CHECK": "on"}; h = self.workdir(cli(["extract", self.doc("zh2.txt", txt)], env=env))
        r = cli(["mark", h, "c001", "--quote", "最后系统把所有处理完毕的批次压缩后保存七年以备审计查阅", "--gist", "库存管理是个很重要而且非常复杂的主题呢"], env=env)
        self.assertEqual(r.returncode, 1); self.assertIn("needs 4 and 3", r.stderr)

class PdfFields(Case):
    INFO = "Title:           A Title\nAuthor:\nCreator:         LaTeX with hyperref\nCreationDate:   Tue Jun 17 13:32:49 2025 AEST\nPages:           51\n"
    def test_an_empty_author_line_does_not_swallow_the_next_line(self):
        from readthisplz import core
        f = core.pdf_fields(self.INFO); self.assertNotIn("author", f); self.assertEqual(f["pages"], 51); self.assertEqual(f["created"], "Tue Jun 17 13:32:49 2025 AEST")
    def test_a_filled_author_line_is_read(self):
        from readthisplz import core
        f = core.pdf_fields(self.INFO.replace("Author:\n", "Author:          Jane Roe; Sam Poe\n")); self.assertEqual(f["author"], "Jane Roe; Sam Poe"); self.assertEqual(f["author_src"], "PDF metadata")

class Facts(Case):
    def setUp(self):
        super().setUp(); self.env = {**os.environ, "RR_CACHE": str(self.cache)}
    def extract(self, f): return self.workdir(cli(["extract", f], env=self.env))

    def test_pdf_pages_come_from_pdfinfo(self):
        p = self.d / "doc.pdf"; p.write_bytes(make_pdf(PAGES)); h = self.extract(str(p))
        r = cli(["facts", h], env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("Pages: 4", r.stdout); self.assertIn("counted by: pdfinfo", r.stdout)

    def test_a_labelled_author_line_is_found_and_its_source_is_named(self):
        h = self.extract(self.doc("n.txt", "Ledger Pipeline Report\nAuthors: Jane Roe, Sam Poe\n\n" + TEXT))
        r = cli(["facts", h], env=self.env)
        self.assertIn("Author: Jane Roe, Sam Poe", r.stdout); self.assertIn("a labelled line near the top", r.stdout)

    def test_a_missing_author_is_said_to_be_missing_not_guessed(self):
        h = self.extract(self.doc("n.txt", TEXT)); r = cli(["facts", h], env=self.env)
        self.assertIn("Author: not stated in the file metadata or as a labelled line", r.stdout); self.assertNotIn("Author: Ledger", r.stdout)

    def test_the_lines_under_the_title_are_shown_as_unverified(self):
        h = self.extract(self.doc("n.txt", "Ledger Pipeline Report\nJane Roe and Sam Poe\nUniversity of Examples\n\n" + HEAD + FILL))
        r = cli(["facts", h], env=self.env); self.assertIn("author UNVERIFIED", r.stdout); self.assertIn("Jane Roe and Sam Poe", r.stdout)

    def test_a_text_file_has_no_pages_and_says_so(self):
        h = self.extract(self.doc("n.txt", TEXT)); self.assertIn("not available (none: this kind of source has no fixed pages)", cli(["facts", h], env=self.env).stdout)

    def test_pptx_counts_slides_and_docx_reads_the_creator(self):
        try: from tests.test_formats import make_pptx, make_docx
        except ImportError: from test_formats import make_pptx, make_docx
        a = self.d / "s.pptx"; make_pptx(a); r = cli(["facts", self.extract(str(a))], env=self.env); self.assertIn("Slides: 2", r.stdout)
        b = self.d / "w.docx"; make_docx(b)
        with zipfile.ZipFile(b, "a") as z: z.writestr("docProps/app.xml", '<Properties xmlns="x"><Pages>7</Pages></Properties>')
        r = cli(["facts", self.extract(str(b))], env=self.env); self.assertIn("Pages: 7", r.stdout)

    def test_a_page_count_in_the_notes_is_not_flagged_as_an_invented_number(self):
        try: from tests.test_formats import make_docx
        except ImportError: from test_formats import make_docx
        b = self.d / "w.docx"; make_docx(b)
        with zipfile.ZipFile(b, "a") as z: z.writestr("docProps/app.xml", '<Properties xmlns="x"><Pages>17</Pages></Properties>')
        h = self.extract(str(b)); self.mark_all_with(h)
        lim = [e["label"] for e in json.loads((pathlib.Path(h) / "ledger.json").read_text())["elements"]]
        n = self.d / "n.md"; n.write_text("Pages: 17\n\nNotes (c001).\n\nNot read: " + "; ".join(lim) + "\n", encoding="utf-8")
        r = cli(["verify", h, str(n)], env=self.env); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_the_facts_line_pasted_into_the_notes_passes_verify_with_no_warning(self):
        try: from tests.test_formats import make_docx
        except ImportError: from test_formats import make_docx
        b = self.d / "w.docx"; make_docx(b)
        with zipfile.ZipFile(b, "a") as z: z.writestr("docProps/app.xml", '<Properties xmlns="x"><Pages>17</Pages></Properties>')
        h = self.extract(str(b)); self.mark_all_with(h)
        line = cli(["facts", h, "--line"], env=self.env).stdout.strip(); self.assertIn("Pages: 17", line)
        lim = [e["label"] for e in json.loads((pathlib.Path(h) / "ledger.json").read_text())["elements"]]
        n = self.d / "n.md"; n.write_text(line + "\n\nNotes (c001).\n\nNot read: " + "; ".join(lim) + "\n", encoding="utf-8")
        r = cli(["verify", h, str(n)], env=self.env); self.assertEqual(r.returncode, 0, r.stdout + r.stderr); self.assertNotIn("WARN", r.stdout)

    def test_a_facts_line_with_a_thousands_separator_passes_verify(self):
        h = self.extract(self.doc("big.txt", "Big Report Title\n\n" + " ".join(f"w{i}" for i in range(1300)) + " the end of this report is here now\n")); self.mark_all_with(h)
        line = cli(["facts", h, "--line"], env=self.env).stdout.strip(); self.assertRegex(line, r"Words: 1,\d{3}")
        n = self.d / "n.md"; n.write_text(line + "\n\nNotes (c001).\n", encoding="utf-8")
        r = cli(["verify", h, str(n)], env=self.env); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a_number_pretending_to_be_the_facts_line_is_still_checked(self):
        try: from tests.test_formats import make_docx
        except ImportError: from test_formats import make_docx
        b = self.d / "w.docx"; make_docx(b)
        h = self.extract(str(b)); self.mark_all_with(h)
        line = cli(["facts", h, "--line"], env=self.env).stdout.strip().replace("Words:", "Words: 99999 and")
        lim = [e["label"] for e in json.loads((pathlib.Path(h) / "ledger.json").read_text())["elements"]]
        n = self.d / "n.md"; n.write_text(line + "\n\nNot read: " + "; ".join(lim) + "\n", encoding="utf-8")
        self.assertEqual(cli(["verify", h, str(n)], env=self.env).returncode, 1)

    def test_overview_is_withheld_until_every_chunk_is_read_then_lists_the_gists(self):
        f = self.doc("n.txt", TEXT); h = self.extract(f); r = cli(["facts", h], env=self.env)
        self.assertIn("OVERVIEW: not available", r.stdout)
        self.mark_all_with(h); r2 = cli(["facts", h], env=self.env)
        self.assertIn("OVERVIEW (one proved line per chunk):", r2.stdout); self.assertIn("c001: gist for c001", r2.stdout)

    def mark_all_with(self, h):
        items = []
        for c in json.loads((pathlib.Path(h) / "ledger.json").read_text())["chunks"]:
            t = (pathlib.Path(h) / "chunks" / f"{c['id']}.txt").read_text(encoding="utf-8").split()
            items.append({"id": c["id"], "quote": " ".join(t[-8:]), "gist": f"gist for {c['id']} with some words"})
        r = cli(["mark-batch", h, "-"], env={**self.env, "RR_GIST_CHECK": "off"}, input=json.dumps(items)); self.assertEqual(r.returncode, 0, r.stderr)

    def test_line_option_prints_one_line_for_the_notes(self):
        p = self.d / "doc.pdf"; p.write_bytes(make_pdf(PAGES)); h = self.extract(str(p))
        r = cli(["facts", h, "--line"], env=self.env); self.assertEqual(len(r.stdout.strip().splitlines()), 1); self.assertTrue(r.stdout.startswith("Title: ")); self.assertIn("Pages: 4", r.stdout)

    def test_digest_carries_the_facts_line(self):
        f = self.doc("n.txt", "Ledger Pipeline Report\nAuthor: Jane Roe\n\n" + TEXT); h = self.extract(f); self.mark_all_with(h)
        self.assertIn("Author: Jane Roe", cli(["digest", h], env=self.env).stdout)

    def test_verify_fails_when_the_notes_state_the_wrong_page_count(self):
        p = self.d / "doc.pdf"; p.write_bytes(make_pdf(PAGES)); h = self.extract(str(p)); self.mark_all_with(h)
        n = self.d / "n.md"; n.write_text("Pages: 9\n\nNotes (c001).\n\nNot read: Fig 1, Eq p4\n", encoding="utf-8")
        r = cli(["verify", h, str(n)], env=self.env); self.assertEqual(r.returncode, 1); self.assertIn("notes say 9 pages, the file has 4", r.stdout + r.stderr)

    def test_verify_accepts_the_right_page_count_and_does_not_flag_it_as_an_invented_number(self):
        p = self.d / "doc.pdf"; p.write_bytes(make_pdf(PAGES)); h = self.extract(str(p)); self.mark_all_with(h)
        lim = cli(["limits", h], env=self.env).stdout
        n = self.d / "n.md"; n.write_text("Pages: 4\n\nNotes (c001).\n\nNot read: " + "; ".join(x["label"] for x in json.loads((pathlib.Path(h) / "ledger.json").read_text())["elements"]) + "\n", encoding="utf-8")
        r = cli(["verify", h, str(n)], env=self.env); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

if __name__ == "__main__":
    import unittest; unittest.main()
