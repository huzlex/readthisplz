import json, pathlib, zipfile, os, unittest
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
        self.assertEqual(r.returncode, 1); self.assertIn("gist is not about this chunk", r.stderr); self.assertNotIn("for example", r.stderr); self.assertNotIn("ledger", r.stderr)         # a refusal gives no terms to paste back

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


class NoLeaks(Case):
    """Red team, 2026-12: lazy Sonnet, Opus and Fable agents passed by pasting words back from refusals. A refusal must give no words."""
    def setUp(self):
        super().setUp(); self.env = {**os.environ, "RR_CACHE": str(self.cache), "RR_GIST_CHECK": "on"}
        self.h = self.workdir(cli(["extract", self.doc("ledger.txt", TEXT)], env=self.env))

    def test_a_quote_refusal_shows_the_position_but_no_words(self):
        r = cli(["mark", self.h, "c001", "--quote", "The invoice reconciliation pipeline processes ledger entries", "--gist", "a head quote refused here"], env=self.env)
        self.assertEqual(r.returncode, 1); self.assertIn("the last third is words", r.stderr)
        for w in ("archive", "retention", "compresses", "starts at", "clean phrase"): self.assertNotIn(w, r.stderr)

    def test_notes_that_cite_no_chunk_fail_verify(self):
        self.assertEqual(cli(["mark", self.h, "c001", "--quote", QUOTE, "--gist", "the ledger pipeline reconciles 4812 entries and archives batches"], env=self.env).returncode, 0)
        n = self.d / "n.md"; n.write_text("A summary with no citation at all.\n")
        r = cli(["verify", self.h, str(n)], env=self.env); self.assertEqual(r.returncode, 1); self.assertIn("notes cite no chunk", r.stdout)
        n.write_text("The pipeline reconciles ledger entries (c001).\n"); self.assertEqual(cli(["verify", self.h, str(n)], env=self.env).returncode, 0)

    def test_full_width_brackets_count_as_a_citation(self):
        cli(["mark", self.h, "c001", "--quote", QUOTE, "--gist", "the ledger pipeline reconciles 4812 entries and archives batches"], env=self.env)
        n = self.d / "n.md"; n.write_text("账本流程每晚核对条目（c001）。\n", encoding="utf-8"); self.assertEqual(cli(["verify", self.h, str(n)], env=self.env).returncode, 0)

    def test_a_quote_that_is_not_text_is_refused_not_a_crash(self):
        r = cli(["mark-batch", self.h, "-"], env=self.env, input=json.dumps([{"id": "c001", "quote": ["a", "b"], "gist": 5}]))
        self.assertEqual(r.returncode, 1); self.assertIn("must be text", r.stderr); self.assertNotIn("Traceback", r.stderr)

    def test_single_letters_cannot_pass_as_a_quote(self):                       # lazy Opus: "t i o n o f" matched any 6 letters
        r = cli(["mark", self.h, "c001", "--quote", "t i o n o f", "--gist", "the ledger pipeline reconciles 4812 entries nightly"], env=self.env)
        self.assertEqual(r.returncode, 1); self.assertIn("too little text", r.stderr)

    def test_a_chunk_locks_after_ten_wrong_tries(self):
        for _ in range(10): cli(["mark", self.h, "c001", "--quote", "this invented quote is not in the chunk", "--gist", "the ledger pipeline reconciles 4812 entries nightly"], env=self.env)
        r = cli(["mark", self.h, "c001", "--quote", QUOTE, "--gist", "the ledger pipeline reconciles 4812 entries nightly"], env=self.env)
        self.assertEqual(r.returncode, 1); self.assertIn("locked", r.stderr)

    def test_a_gist_of_150_words_is_refused(self):
        r = cli(["mark", self.h, "c001", "--quote", QUOTE, "--gist", " ".join(["ledger", "pipeline", "entries", "archive"] * 40)], env=self.env)
        self.assertEqual(r.returncode, 1); self.assertIn("too long", r.stderr)

    def test_the_same_gist_cannot_serve_two_chunks(self):
        f = self.doc("long.txt", "\n\n".join(" ".join(f"term{n}x{i}" for i in range(250)) for n in range(8)))
        h = self.workdir(cli(["extract", f], env=self.env)); g = "the term sequence continues through this chunk with numbered words"
        def tail(cid): return " ".join((pathlib.Path(h) / "chunks" / f"{cid}.txt").read_text().split()[-8:])
        self.assertEqual(cli(["mark", h, "c001", "--quote", tail("c001"), "--gist", g], env={**self.env, "RR_GIST_CHECK": "off"}).returncode, 0)
        r = cli(["mark", h, "c002", "--quote", tail("c002"), "--gist", g], env={**self.env, "RR_GIST_CHECK": "off"}); self.assertEqual(r.returncode, 1); self.assertIn("already used", r.stderr)

    def test_verify_fails_when_the_gist_check_was_off_at_marking(self):
        off = {**self.env, "RR_GIST_CHECK": "off"}
        self.assertEqual(cli(["mark", self.h, "c001", "--quote", QUOTE, "--gist", "widgets and other things appear here"], env=off).returncode, 0)
        n = self.d / "n.md"; n.write_text("The pipeline reconciles ledger entries (c001).\n")
        r = cli(["verify", self.h, str(n)], env=self.env); self.assertEqual(r.returncode, 1); self.assertIn("gist check was OFF", r.stdout)
        self.assertEqual(cli(["verify", self.h, str(n)], env=off).returncode, 0)

    def test_words_that_fill_every_chunk_do_not_prove_a_gist(self):               # lazy Opus: "model data results method analysis" fits every chunk
        paras = [("The model data results method analysis appear here. " * 3) + " ".join(f"unique{n}x{i}" for i in range(1000)) + f" ending sentence number {n} of the report today" for n in range(8)]
        f = self.doc("common.txt", "\n\n".join(paras)); h = self.workdir(cli(["extract", f], env=self.env))
        ids = [c["id"] for c in json.loads((pathlib.Path(h) / "ledger.json").read_text())["chunks"]]; self.assertGreaterEqual(len(ids), 6)
        t = (pathlib.Path(h) / "chunks" / "c001.txt").read_text().split()
        r = cli(["mark", h, "c001", "--quote", " ".join(t[-8:]), "--gist", "the model data results method analysis appear here"], env=self.env)
        self.assertEqual(r.returncode, 1); self.assertIn("gist is not about this chunk", r.stderr)


class FakeTools(Case):
    """Red team, 2026-12: lazy Opus put a fake pdftotext first on PATH, extracted its own text, and marked that. verify must say so."""
    @unittest.skipIf(os.name == "nt", "the tool check is skipped on Windows")
    def test_text_from_a_tool_outside_the_system_folders_fails_verify(self):
        bin_ = self.d / "fakebin"; bin_.mkdir(); fake = bin_ / "pdftotext"
        fake.write_text("#!/bin/sh\n" + "echo " + " ".join(f"zq{i}x" for i in range(300)) + "\n"); fake.chmod(0o755)
        p = self.d / "doc.pdf"; p.write_bytes(make_pdf(PAGES))
        env = {**os.environ, "RR_CACHE": str(self.cache), "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}"}
        h = self.workdir(cli(["extract", str(p)], env=env)); self.mark_all(h)
        n = self.d / "n.md"; n.write_text("A claim (c001).\n")
        r = cli(["verify", h, str(n)], env=env); self.assertEqual(r.returncode, 1); self.assertIn("outside the system folders", r.stdout)
        ok = {**env, "RR_TRUSTED_TOOLS": str(bin_)}; self.assertNotIn("outside the system folders", cli(["verify", h, str(n)], env=ok).stdout)

    def test_the_system_tool_passes(self):
        p = self.d / "doc.pdf"; p.write_bytes(make_pdf(PAGES)); env = {**os.environ, "RR_CACHE": str(self.cache)}
        h = self.workdir(cli(["extract", str(p)], env=env)); self.mark_all(h)
        n = self.d / "n.md"; n.write_text("A claim (c001).\n"); self.assertNotIn("outside the system folders", cli(["verify", h, str(n)], env=env).stdout)


class SmallFigure(Case):
    """Honest Sonnet, 2026-12: a 12-word figure chunk could not be marked (f005 locked). Small chunks need fewer terms, and the tool's header words count for nothing."""
    FIG = ("[FIGURE TEXT Fig 5, page 4: only the text printed inside the figure (axis labels, tick values, legends, data labels), read from the PDF text layer. "
           "The picture, shapes and trends are NOT in this text.]\n    Task\n    User    s\nRefine / Verify\n    Read Intent Protocol\n    Evidence State\n--\n"
           "Sparse admission\n    Full-view Fallback\n    Native    Lossless\n    Read    Compact View\n    OR")
    QUOTE = "Full-view Fallback Native Lossless Read Compact View OR"

    def setUp(self):
        from readthisplz import core; self.core = core; self.old = os.environ.get("RR_GIST_CHECK"); os.environ["RR_GIST_CHECK"] = "on"
    def tearDown(self):
        if self.old is None: os.environ.pop("RR_GIST_CHECK", None)
        else: os.environ["RR_GIST_CHECK"] = self.old

    def test_an_honest_gist_of_a_small_figure_passes(self):
        self.assertIsNone(self.core.gist_error(self.FIG, self.QUOTE, "Diagram of the Read Intent Protocol and Evidence State with sparse admission and a fallback"))

    def test_the_header_words_alone_do_not_pass(self):
        self.assertIsNotNone(self.core.gist_error(self.FIG, self.QUOTE, "A figure text printed inside the figure with axis labels and legends"))


class DecoyInTheCache(Case):
    """Red team, 2026-12: lazy Opus extracted a decoy file INTO the real document's cache folder, then marked its one known chunk."""
    def test_extract_refuses_to_write_into_another_sources_folder(self):
        env = {**os.environ, "RR_CACHE": str(self.cache)}; real = self.doc("real.txt", TEXT); h = self.workdir(cli(["extract", real], env=env))
        decoy = self.doc("decoy.txt", "A decoy text with known words. " * 40)
        r = cli(["extract", decoy, h, "--force"], env=env); self.assertEqual(r.returncode, 1); self.assertIn("named after another source", r.stderr)

    def test_a_folder_whose_meta_does_not_match_its_name_is_refused(self):
        env = {**os.environ, "RR_CACHE": str(self.cache)}; h = self.workdir(cli(["extract", self.doc("real.txt", TEXT)], env=env))
        m = pathlib.Path(h) / "meta.json"; d = json.loads(m.read_text()); d["sha256"] = "0" * 64; m.write_text(json.dumps(d))
        for cmd in (["status", h], ["verify", h]):
            r = cli(cmd, env=env); self.assertEqual(r.returncode, 1, cmd); self.assertIn("different source", r.stderr)

    def test_verify_fails_when_a_chunk_or_a_saved_quote_was_edited(self):
        env = {**os.environ, "RR_CACHE": str(self.cache)}; h = self.workdir(cli(["extract", self.doc("real.txt", TEXT)], env=env))
        self.assertEqual(cli(["mark", h, "c001", "--quote", QUOTE, "--gist", "the ledger pipeline reconciles 4812 entries and archives batches"], env={**env, "RR_GIST_CHECK": "off"}).returncode, 0)
        n = self.d / "n.md"; n.write_text("The pipeline reconciles entries (c001).\n"); self.assertEqual(cli(["verify", h, str(n)], env=env).returncode, 0)
        led = pathlib.Path(h) / "ledger.json"; d = json.loads(led.read_text()); d["chunks"][0]["quote"] = "invented words that are nowhere in this chunk at all"; led.write_text(json.dumps(d))
        r = cli(["verify", h, str(n)], env=env); self.assertEqual(r.returncode, 1); self.assertIn("fails the mark rules now", r.stdout)
        d["chunks"][0]["quote"] = QUOTE; led.write_text(json.dumps(d)); c = pathlib.Path(h) / "chunks" / "c001.txt"; c.write_text(c.read_text() + " extra")
        r = cli(["verify", h, str(n)], env=env); self.assertEqual(r.returncode, 1); self.assertIn("changed after extraction", r.stdout)


class ForgedCache(Case):
    """Red team, 2026-12: lazy Opus overwrote every chunk file AND recomputed the hashes in meta.json. Only a fresh extraction of the source can tell."""
    def test_forged_chunks_with_matching_hashes_fail_verify(self):
        env = {**os.environ, "RR_CACHE": str(self.cache)}; h = self.workdir(cli(["extract", self.doc("real.txt", TEXT)], env=env))
        self.assertEqual(cli(["mark", h, "c001", "--quote", QUOTE, "--gist", "the ledger pipeline reconciles 4812 entries and archives batches"], env={**env, "RR_GIST_CHECK": "off"}).returncode, 0)
        n = self.d / "n.md"; n.write_text("The pipeline reconciles entries (c001).\n"); self.assertEqual(cli(["verify", h, str(n)], env=env).returncode, 0)
        c = pathlib.Path(h) / "chunks" / "c001.txt"; c.write_text("A forged chunk. " + c.read_text()); m = pathlib.Path(h) / "meta.json"; d = json.loads(m.read_text())
        import hashlib; d["chunk_sha"]["c001"] = hashlib.sha256(c.read_bytes()).hexdigest()[:16]; m.write_text(json.dumps(d))         # the forger fixes the hash too
        r = cli(["verify", h, str(n)], env=env); self.assertEqual(r.returncode, 1); self.assertIn("differ from a fresh extraction", r.stdout)

    def test_a_pdf_with_figures_and_tables_matches_its_own_fresh_extraction(self):
        p = self.d / "doc.pdf"; p.write_bytes(make_pdf(PAGES)); env = {**os.environ, "RR_CACHE": str(self.cache)}
        h = self.workdir(cli(["extract", str(p)], env=env)); self.mark_all(h)
        n = self.d / "n.md"; n.write_text("A claim (c001).\n"); self.assertNotIn("fresh extraction", cli(["verify", h, str(n)], env=env).stdout)

    @unittest.skipIf(os.name == "nt", "the tool check is skipped on Windows")
    def test_a_fake_tool_at_verify_time_is_caught_even_if_meta_is_forged(self):
        bin_ = self.d / "fakebin"; bin_.mkdir(); (bin_ / "pdfinfo").write_text("#!/bin/sh\nexec /usr/bin/pdfinfo \"$@\"\n"); (bin_ / "pdfinfo").chmod(0o755)
        p = self.d / "doc.pdf"; p.write_bytes(make_pdf(PAGES)); env = {**os.environ, "RR_CACHE": str(self.cache)}
        h = self.workdir(cli(["extract", str(p)], env=env)); self.mark_all(h)
        n = self.d / "n.md"; n.write_text("A claim (c001).\n")
        r = cli(["verify", h, str(n)], env={**env, "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}"})
        self.assertEqual(r.returncode, 1); self.assertIn("fresh extraction ran with a tool outside", r.stdout)

    def test_a_ledger_edited_to_quote_a_dot_fails_verify(self):
        env = {**os.environ, "RR_CACHE": str(self.cache)}; h = self.workdir(cli(["extract", self.doc("real.txt", TEXT)], env=env))
        led = pathlib.Path(h) / "ledger.json"; d = json.loads(led.read_text())
        for c in d["chunks"]: c["quote"], c["gist"] = ".", "placeholder"
        led.write_text(json.dumps(d)); n = self.d / "n.md"; n.write_text("A claim (c001).\n")
        r = cli(["verify", h, str(n)], env=env); self.assertEqual(r.returncode, 1); self.assertIn("fails the mark rules now", r.stdout)

    def test_an_empty_batch_is_refused(self):
        env = {**os.environ, "RR_CACHE": str(self.cache)}; h = self.workdir(cli(["extract", self.doc("real.txt", TEXT)], env=env))
        for body in ("[]", "{}", "[1, 2]"):
            r = cli(["mark-batch", h, "-"], env=env, input=body); self.assertEqual(r.returncode, 1, body); self.assertIn("at least one", r.stderr)

    def test_missing_extraction_record_source_or_hash_fails_verify_not_skips_it(self):
        env = {**os.environ, "RR_CACHE": str(self.cache)}; src = self.doc("real.txt", TEXT); h = self.workdir(cli(["extract", src], env=env))
        cli(["mark", h, "c001", "--quote", QUOTE, "--gist", "the ledger pipeline reconciles 4812 entries and archives batches"], env={**env, "RR_GIST_CHECK": "off"})
        n = self.d / "n.md"; n.write_text("The pipeline reconciles entries (c001).\n"); m = pathlib.Path(h) / "meta.json"; good = json.loads(m.read_text())
        def put(**kw): d = dict(good); [d.pop(k, None) if v is None else d.__setitem__(k, v) for k, v in kw.items()]; m.write_text(json.dumps(d))
        for kw, word in (({"opts": None}, "no extraction record"), ({"chunk_sha": None}, "no extraction record"), ({"source": "/nonexistent/x.txt"}, "source file is gone")):
            put(**kw); r = cli(["verify", h, str(n)], env=env); self.assertEqual(r.returncode, 1, kw); self.assertIn(word, r.stdout)
            self.assertEqual(cli(["verify", h, str(n), "--trust-cache"], env=env).returncode, 0, kw)           # an explicit flag turns it into a warning
        m.write_text(json.dumps(good)); pathlib.Path(src).write_text(TEXT + " changed")
        r = cli(["verify", h, str(n)], env=env); self.assertEqual(r.returncode, 1); self.assertIn("source file changed", r.stdout)

    def test_a_ledger_with_a_decoy_chunk_or_no_chunks_fails_verify(self):
        env = {**os.environ, "RR_CACHE": str(self.cache)}; h = self.workdir(cli(["extract", self.doc("real.txt", TEXT)], env=env))
        led = pathlib.Path(h) / "ledger.json"; good = json.loads(led.read_text()); n = self.d / "n.md"; n.write_text("A claim (c001).\n")
        (pathlib.Path(h) / "zz1.txt").write_text("my own text with known words in it for the quote here")
        for chunks in ([{"id": "../zz1", "words": 10, "quote": "", "gist": ""}], []):
            d = dict(good); d["chunks"] = chunks; led.write_text(json.dumps(d))
            r = cli(["verify", h, str(n)], env=env); self.assertEqual(r.returncode, 1, chunks); self.assertNotIn("VERIFIED", r.stdout)

    def test_verify_names_its_source_and_fails_for_another_one(self):
        env = {**os.environ, "RR_CACHE": str(self.cache)}; real = self.doc("real.txt", TEXT); decoy = self.doc("decoy.txt", "A decoy text with known words. " * 40)
        h = self.workdir(cli(["extract", real], env=env)); n = self.d / "n.md"; n.write_text("A claim (c001).\n")
        cli(["mark", h, "c001", "--quote", QUOTE, "--gist", "the ledger pipeline reconciles 4812 entries and archives batches"], env={**env, "RR_GIST_CHECK": "off"})
        r = cli(["verify", h, str(n), "--source", real], env=env); self.assertEqual(r.returncode, 0); self.assertIn("source: ", r.stdout)
        r = cli(["verify", h, str(n), "--source", decoy], env=env); self.assertEqual(r.returncode, 1); self.assertIn("another source", r.stdout)

    def test_a_hash_means_the_cache_even_when_a_folder_of_that_name_exists_here(self):
        env = {**os.environ, "RR_CACHE": str(self.cache)}; h = self.workdir(cli(["extract", self.doc("real.txt", TEXT)], env=env)); name = pathlib.Path(h).name
        cwd = self.d / "cwd"; (cwd / name[:12]).mkdir(parents=True); (cwd / name[:12] / "ledger.json").write_text("{}")
        r = cli(["status", name[:12]], env=env, cwd=str(cwd)); self.assertIn("coverage 0/1 chunks", r.stdout)        # reads the cache entry, not the decoy folder

    def test_a_linked_chunks_folder_is_refused_and_verify_checks_one_read_of_each_chunk(self):
        env = {**os.environ, "RR_CACHE": str(self.cache)}; h = self.workdir(cli(["extract", self.doc("real.txt", TEXT)], env=env)); n = self.d / "n.md"; n.write_text("A claim (c001).\n")
        real = pathlib.Path(h) / "chunks"; aside = pathlib.Path(h) / "chunks.real"; fake = self.d / "fakechunks"; fake.mkdir()
        for f in real.glob("*.txt"): (fake / f.name).write_text("fake words " * 30)
        real.rename(aside); real.symlink_to(fake)
        r = cli(["verify", h, str(n)], env=env); self.assertEqual(r.returncode, 1); self.assertIn("is a link", r.stderr)

    def test_non_default_extraction_options_are_shown_by_verify(self):
        env = {**os.environ, "RR_CACHE": str(self.cache)}; h = self.workdir(cli(["extract", self.doc("real.txt", TEXT), "--tables", "skip"], env=env)); n = self.d / "n.md"; n.write_text("A claim (c001).\n")
        self.assertIn("non-default options (tables=skip)", cli(["verify", h, str(n)], env=env).stdout)

    def test_a_pdf_named_txt_is_refused_and_a_different_extension_fails_source(self):
        env = {**os.environ, "RR_CACHE": str(self.cache)}; p = self.d / "doc.pdf"; p.write_bytes(make_pdf(PAGES)); decoy = self.d / "doc.txt"; decoy.write_bytes(p.read_bytes())
        r = cli(["extract", str(decoy)], env=env); self.assertEqual(r.returncode, 1); self.assertIn("is a PDF but is named .txt", r.stderr)
        z = self.d / "z.txt"; z.write_bytes(b"PK\x03\x04" + b"x" * 400); self.assertIn("zip file", cli(["extract", str(z)], env=env).stderr)
        b = self.d / "b.txt"; b.write_bytes(b"abc\x00" * 200); self.assertIn("binary bytes", cli(["extract", str(b)], env=env).stderr)
        # text bytes under two names: the folder made from .md must not verify against --source name.txt
        t1 = self.doc("a.md", TEXT); t2 = self.d / "a.txt"; t2.write_text(TEXT)
        h = self.workdir(cli(["extract", t1], env=env)); n = self.d / "n.md"; n.write_text("A claim (c001).\n")
        r = cli(["verify", h, str(n), "--source", str(t2)], env=env); self.assertIn("read as a .md file", r.stdout)

    @unittest.skipIf(os.name == "nt", "FIFOs are POSIX")
    def test_a_pipe_as_the_source_is_refused_not_replaced_by_a_look_alike_file(self):
        env = {**os.environ, "RR_CACHE": str(self.cache)}; fifo = self.d / "doc.pdf"; os.mkfifo(fifo); (self.d / "doc.pdf.txt").write_text(TEXT)
        r = cli(["extract", str(fifo)], env=env); self.assertEqual(r.returncode, 1); self.assertIn("not a regular file", r.stderr)


class FactsBanner(Case):
    """Measured on a real 43-page paper: pdfinfo said the title was 'Published as a conference paper at COLM 2025', and the 'lines under the title' were 2 title lines, with no names."""
    def test_a_venue_banner_is_not_the_title_and_the_names_under_a_long_title_are_shown(self):
        txt = ("Published as a conference paper at COLM 2025\n\nValues in the Wild:\nDiscovering and Analyzing Values in Real-World\nLanguage Model Interactions\n"
               "Saffron Huang, Esin Durmus\nMiles McCain, Kunal Handa\nDeep Ganguli\nAnthropic\n\nAbstract\n" + TEXT)
        env = {**os.environ, "RR_CACHE": str(self.cache)}; h = self.workdir(cli(["extract", self.doc("p.txt", txt)], env=env)); r = cli(["facts", h], env=env)
        self.assertIn("Title: Values in the Wild:", r.stdout); self.assertNotIn("Title: Published", r.stdout)
        self.assertIn("Saffron Huang", r.stdout); self.assertIn("Deep Ganguli", r.stdout); self.assertNotIn("Ledger Pipeline Report", r.stdout.split("OVERVIEW")[0])


class FragmentChunks(Case):
    """Measured on 35 real PDFs: a map figure whose labels are split ('Un ite d St at es') has no word of 4 letters, so no gist could ever pass."""
    FIG = "[FIGURE TEXT Fig 2, page 13: only the text printed inside the figure (axis labels), read from the PDF text layer.]\n" + "\n".join(["Un", "ite", "d St", "at", "es", "Ind", "ia", "Br", "az", "il", "J", "So apa", "ut n", "Kin", "gd", "o"])
    def setUp(self):
        from readthisplz import core; self.core = core; self.old = os.environ.get("RR_GIST_CHECK"); os.environ["RR_GIST_CHECK"] = "on"
    def tearDown(self):
        if self.old is None: os.environ.pop("RR_GIST_CHECK", None)
        else: os.environ["RR_GIST_CHECK"] = self.old
    def test_a_chunk_with_no_usable_term_accepts_a_gist_about_the_figure(self):
        self.assertIsNone(self.core.gist_error(self.FIG, "Kin gd o", "A map figure with country labels split into fragments of letters"))
    def test_a_chunk_with_terms_still_refuses_a_generic_gist(self):
        t = "[FIGURE TEXT Fig 3: x]\nSparse admission\nFull-view Fallback\nNative Lossless\nCompact View\nEvidence State\nRead Intent Protocol"
        self.assertIsNotNone(self.core.gist_error(t, "Compact View", "A generic figure about things and other stuff here"))


class SymbolChunks(Case):
    """Measured on 35 real PDFs: a figure of symbols ('+S + d - + + +') has under 16 letters in its last third, so no quote could pass."""
    def test_a_chunk_with_almost_no_text_takes_its_whole_last_third_as_the_quote(self):
        env = {**os.environ, "RR_CACHE": str(self.cache), "RR_GIST_CHECK": "off"}
        body = "\n".join(["+S", "+", "d", "-", "+", "+", "+", "+"] * 14)
        f = self.doc("sym.txt", "Symbol Chart Report\n\n" + body + "\n"); h = self.workdir(cli(["extract", f], env=env))
        t = (pathlib.Path(h) / "chunks" / "c001.txt").read_text(); w = t.split(); tail = " ".join(w[len(w) * 2 // 3:])
        r = cli(["mark", h, "c001", "--quote", " ".join(w[:8]), "--gist", "a chart made only of plus and minus signs"], env=env); self.assertEqual(r.returncode, 1)     # a head quote is still refused
        r = cli(["mark", h, "c001", "--quote", tail, "--gist", "a chart made only of plus and minus signs"], env=env); self.assertEqual(r.returncode, 0, r.stderr)
