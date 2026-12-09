import uuid
try: from tests.helpers import cli
except ImportError: from helpers import cli
import os, pathlib, subprocess, sys, tempfile, unittest, json
ROOT = pathlib.Path(__file__).resolve().parents[1]
os.environ["PYTHONPATH"] = str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")   # subprocesses can import the package
CMD = [sys.executable, "-m", "readthisplz"]
CORE = ROOT / "readthisplz" / "core.py"

def rr(*a): return cli([*a])
DOC = "\n\n".join(" ".join(f"w{n}x{i}" for i in range(250)) for n in range(8))

class T(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp()); (self.d / "p.txt").write_text(DOC)
        self.o = str(self.d / "out"); rr("extract", str(self.d / "p.txt"), self.o)
        self.n = len(json.loads((pathlib.Path(self.o) / "ledger.json").read_text())["chunks"])
    def test_head_quote_is_refused(self):
        r = rr("mark", self.o, "c001", "--quote", "w0x0 w0x1 w0x2 w0x3 w0x4 w0x5 w0x6", "--gist", "five words are enough here")
        self.assertNotEqual(r.returncode, 0)
    def test_tail_quote_is_accepted_and_invented_is_refused(self):
        t = (pathlib.Path(self.o) / "chunks" / "c001.txt").read_text().split()
        ok = rr("mark", self.o, "c001", "--quote", " ".join(t[-8:]), "--gist", "the chunk ends with these words")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        bad = rr("mark", self.o, "c002", "--quote", "this sentence was never in the paper at all", "--gist", "invented quote should fail")
        self.assertNotEqual(bad.returncode, 0)
    def test_verify_fails_until_every_chunk_is_marked(self):
        self.assertNotEqual(rr("verify", self.o).returncode, 0)
        for i in range(1, self.n + 1):
            cid = f"c{i:03d}"; t = (pathlib.Path(self.o) / "chunks" / f"{cid}.txt").read_text().split()
            rr("mark", self.o, cid, "--quote", " ".join(t[-8:]), "--gist", "marks this chunk as read now " + uuid.uuid4().hex[:6])
        self.assertEqual(rr("verify", self.o).returncode, 0)
    def test_note_with_fake_quote_fails_verify(self):
        for i in range(1, self.n + 1):
            cid = f"c{i:03d}"; t = (pathlib.Path(self.o) / "chunks" / f"{cid}.txt").read_text().split()
            rr("mark", self.o, cid, "--quote", " ".join(t[-8:]), "--gist", "marks this chunk as read now " + uuid.uuid4().hex[:6])
        note = self.d / "n.md"; note.write_text('> "a quote that the paper never contained anywhere" (c001)\n')
        self.assertNotEqual(rr("verify", self.o, str(note)).returncode, 0)
    def test_vault_refuses_before_full_coverage(self):
        self.assertNotEqual(rr("vault", self.o, str(self.d / "v")).returncode, 0)

    def _mark_all(self):
        for i in range(1, self.n + 1):
            cid = f"c{i:03d}"; t = (pathlib.Path(self.o) / "chunks" / f"{cid}.txt").read_text().split()
            r = rr("mark", self.o, cid, "--quote", " ".join(t[-8:]), "--gist", "marks this chunk as read now " + uuid.uuid4().hex[:6]); assert r.returncode == 0, r.stderr
    def test_marks_need_no_order_but_each_chunk_needs_its_own_tail_quote(self):
        t2 = (pathlib.Path(self.o) / "chunks" / "c002.txt").read_text().split(); t3 = (pathlib.Path(self.o) / "chunks" / "c003.txt").read_text().split()
        self.assertEqual(rr("mark", self.o, "c002", "--quote", " ".join(t2[-8:]), "--gist", "marking the second chunk first is fine").returncode, 0)
        self.assertNotEqual(rr("mark", self.o, "c003", "--quote", " ".join(t3[:8]), "--gist", "a quote from the head must still be refused").returncode, 0)
        self.assertIn("coverage 1/", rr("status", self.o).stdout)

    def test_invented_number_in_note_fails_and_source_number_passes(self):
        d = pathlib.Path(tempfile.mkdtemp()); f = d / "n.txt"; f.write_text(" ".join(f"w{i}" for i in range(300)) + " the count was 249 units and returns were 17.5 percent over 90 days"); o = str(d / "o"); rr("extract", str(f), o)
        tt = (pathlib.Path(o) / "chunks" / "c001.txt").read_text().split(); rr("mark", o, "c001", "--quote", " ".join(tt[-8:]), "--gist", "marks this chunk as read now " + uuid.uuid4().hex[:6])
        good = d / "g.md"; good.write_text("The count was 249 (c001) and returns were 17.5% over 90 days (c001).\n"); self.assertEqual(rr("verify", o, str(good)).returncode, 0, rr("verify", o, str(good)).stdout)
        bad = d / "b.md"; bad.write_text("Returns were 41.7% over 90 days (c001).\n"); r = rr("verify", o, str(bad)); self.assertNotEqual(r.returncode, 0); self.assertIn("41.7", r.stdout)
        self.assertEqual(rr("verify", o, str(bad), "--allow", "41.7%").returncode, 0)

    def test_a_number_must_match_as_a_whole_number_not_as_part_of_a_longer_one(self):
        d = pathlib.Path(tempfile.mkdtemp()); f = d / "w.txt"; f.write_text(" ".join(f"w{i}" for i in range(300)) + " the value was 195 units and 1,250 items in total"); o = str(d / "o"); rr("extract", str(f), o)
        tt = (pathlib.Path(o) / "chunks" / "c001.txt").read_text().split(); rr("mark", o, "c001", "--quote", " ".join(tt[-8:]), "--gist", "marks this chunk as read now " + uuid.uuid4().hex[:6])
        n = d / "n.md"; n.write_text("The value was 95 units (c001).\n"); r = rr("verify", o, str(n)); self.assertNotEqual(r.returncode, 0); self.assertIn("number 95 is not in the source", r.stdout)     # 95 is inside 195: not a match
        n.write_text("The value was 195 units and 1250 items (c001).\n"); self.assertEqual(rr("verify", o, str(n)).returncode, 0)                                            # commas are ignored

    def test_giant_single_paragraph_is_still_chunked(self):
        (self.d / "g.txt").write_text(" ".join(f"t{i}" for i in range(5000)))
        rr("extract", str(self.d / "g.txt"), str(self.d / "go"))
        self.assertGreaterEqual(len(json.loads((self.d / "go" / "ledger.json").read_text())["chunks"]), 5)
    def test_duplicate_quote_refused(self):
        t = (pathlib.Path(self.o) / "chunks" / "c001.txt").read_text().split()
        q = " ".join(t[-8:]); rr("mark", self.o, "c001", "--quote", q, "--gist", "first use of this quote ok")
        self.assertNotEqual(rr("mark", self.o, "c002", "--quote", q, "--gist", "reusing the same quote again").returncode, 0)
    def test_next_prints_first_unread_chunk(self):
        self.assertIn("--- c001", rr("next", self.o).stdout)


    def test_next_n_prints_several_and_batch_marks_in_order(self):
        out = rr("next", self.o, "-n", "3").stdout
        self.assertIn("--- c001", out); self.assertIn("--- c003", out); self.assertNotIn("--- c004", out)
        items = []
        for i in range(1, 4):
            t = (pathlib.Path(self.o) / "chunks" / f"c{i:03d}.txt").read_text().split()
            items.append({"id": f"c{i:03d}", "quote": " ".join(t[-8:]), "gist": f"batch marked chunk gist ok {i}"})
        f = pathlib.Path(self.o) / "b.json"; f.write_text(json.dumps(items))
        r = rr("mark-batch", self.o, str(f)); self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("coverage 3/", rr("status", self.o).stdout)

    def test_batch_keeps_earlier_marks_and_stops_at_first_refusal(self):
        t1 = (pathlib.Path(self.o) / "chunks" / "c001.txt").read_text().split()
        items = [{"id": "c001", "quote": " ".join(t1[-8:]), "gist": "first one is a good mark"},
                 {"id": "c002", "quote": "never in the paper at all sorry", "gist": "second one is a fake quote"}]
        f = pathlib.Path(self.o) / "b.json"; f.write_text(json.dumps(items))
        r = rr("mark-batch", self.o, str(f)); self.assertNotEqual(r.returncode, 0)
        self.assertIn("Saved: c001", r.stderr); self.assertIn("coverage 1/", rr("status", self.o).stdout)

    def test_batch_saves_every_valid_entry_even_after_a_bad_one(self):
        c = lambda i: (pathlib.Path(self.o) / "chunks" / f"c{i:03d}.txt").read_text().split()
        items = [{"id": "c002", "quote": " ".join(c(2)[-8:]), "gist": "second chunk is valid and saved"}, {"id": "c001", "quote": "too short", "gist": "first chunk has a bad quote here"},
                 {"id": "c003", "quote": " ".join(c(3)[-8:]), "gist": "third chunk is valid and saved too"}]
        f = pathlib.Path(self.o) / "b.json"; f.write_text(json.dumps(items)); r = rr("mark-batch", self.o, str(f))
        self.assertNotEqual(r.returncode, 0); self.assertIn("Saved: c002, c003", r.stderr); self.assertIn("c001: quote under 6 words", r.stderr); self.assertNotIn("c002:", r.stderr.split("Saved:")[1])
        self.assertIn("coverage 2/", rr("status", self.o).stdout)

    def test_curly_apostrophe_in_source_matches_ascii_quote(self):
        d = pathlib.Path(tempfile.mkdtemp()); body = " ".join(f"u{i}" for i in range(300)) + " the author\u2019s model is not \u201csparse\u201d at all today"
        (d / "c.txt").write_text(body, encoding="utf-8"); o = str(d / "o"); rr("extract", str(d / "c.txt"), o)
        r = rr("mark", o, "c001", "--quote", "the author's model is not \"sparse\" at all today", "--gist", "typography folding works in the check")
        self.assertEqual(r.returncode, 0, r.stderr)


    def test_batch_reports_every_problem_at_once(self):
        t = lambda i: (pathlib.Path(self.o) / "chunks" / f"c{i:03d}.txt").read_text().split()
        items = [{"id": "c001", "quote": " ".join(t(1)[-8:]), "gist": "the first entry here is valid"},
                 {"id": "c002", "quote": "short quote", "gist": "second entry has a quote that is too short"},
                 {"id": "c003", "quote": "never in the paper at all today friend", "gist": "third entry has an invented quote"}]
        f = pathlib.Path(self.o) / "b.json"; f.write_text(json.dumps(items)); r = rr("mark-batch", self.o, str(f))
        self.assertNotEqual(r.returncode, 0); self.assertIn("Saved: c001", r.stderr)
        self.assertIn("c002: quote under 6 words", r.stderr); self.assertIn("c003: quote is not from the LAST THIRD", r.stderr)    # both errors, one call

    def test_quote_matches_even_if_only_letter_case_differs(self):
        t = (pathlib.Path(self.o) / "chunks" / "c001.txt").read_text().split()
        r = rr("mark", self.o, "c001", "--quote", " ".join(t[-8:]).upper(), "--gist", "an upper case quote still matches here"); self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_tiny_last_chunk_is_merged_into_the_one_before(self):
        d = pathlib.Path(tempfile.mkdtemp()); f = d / "t.txt"
        f.write_text("\n\n".join(" ".join(f"a{n}x{i}" for i in range(300)) for n in range(3)) + "\n\nacknowledgments are short here")
        r = rr("extract", str(f), str(d / "o")); self.assertEqual(r.returncode, 0, r.stderr)
        chunks = json.loads((d / "o" / "ledger.json").read_text())["chunks"]
        self.assertTrue(all(c["words"] >= 150 for c in chunks)); self.assertIn("acknowledgments", (d / "o" / "chunks" / f"{chunks[-1]['id']}.txt").read_text())

    def test_numbers_inside_the_not_read_section_are_not_checked_against_the_source(self):
        n = pathlib.Path(self.o) / "n.md"; n.write_text("Summary only (c001).\n\nNot read: nothing, 9999 words covered\n")
        for i in range(1, self.n + 1):
            t = (pathlib.Path(self.o) / "chunks" / f"c{i:03d}.txt").read_text().split()
            rr("mark", self.o, f"c{i:03d}", "--quote", " ".join(t[-8:]), "--gist", "marks this chunk as read now " + uuid.uuid4().hex[:6])
        self.assertEqual(rr("verify", self.o, str(n)).returncode, 0)


    def test_refusal_says_where_the_last_third_starts_and_that_hint_works(self):
        txt = (pathlib.Path(self.o) / "chunks" / "c001.txt").read_text(); w = txt.split()
        r = rr("mark", self.o, "c001", "--quote", " ".join(w[:8]), "--gist", "a head quote that must be refused here"); self.assertNotEqual(r.returncode, 0)
        k = len(w) * 2 // 3; self.assertIn(f"the last third is words {k + 1}-{len(w)} of {len(w)}", r.stderr); self.assertNotIn("it starts at", r.stderr)         # a refusal shows the position only: no words to paste back
        self.assertEqual(rr("mark", self.o, "c001", "--quote", " ".join(w[k + 1:k + 9]), "--gist", "a quote copied from the last third works").returncode, 0)

    def test_next_prints_the_hint_before_the_agent_has_to_guess(self):
        out = rr("next", self.o).stdout; self.assertIn("quote 6+ words from the last third. the last third is words", out)

    def test_hyphen_space_and_case_differences_from_pdf_extraction_do_not_refuse_a_true_quote(self):
        d = pathlib.Path(tempfile.mkdtemp()); body = " ".join(f"p{i}" for i in range(300)) + " the ecosystem-level plan is non-bypassable by design today"
        (d / "h.txt").write_text(body); o = str(d / "o"); rr("extract", str(d / "h.txt"), o)
        r = rr("mark", o, "c001", "--quote", "The ecosystemlevel plan is nonbypassable by design", "--gist", "hyphen differences are tolerated here"); self.assertEqual(r.returncode, 0, r.stderr)

    def _marked(self):
        for i in range(1, self.n + 1):
            t = (pathlib.Path(self.o) / "chunks" / f"c{i:03d}.txt").read_text().split(); rr("mark", self.o, f"c{i:03d}", "--quote", " ".join(t[-8:]), "--gist", "marks this chunk as read now " + uuid.uuid4().hex[:6])

    def test_verify_names_the_chunk_where_a_miscited_number_really_is(self):
        d = pathlib.Path(tempfile.mkdtemp()); f = d / "m.txt"
        f.write_text("\n\n".join(" ".join(f"a{n}x{i}" for i in range(300)) + (" the total was 4817 units" if n == 2 else "") for n in range(4))); o = str(d / "o"); rr("extract", str(f), o)
        import json as _j; ids = [c["id"] for c in _j.loads((pathlib.Path(o) / "ledger.json").read_text())["chunks"]]
        for cid in ids:
            tt = (pathlib.Path(o) / "chunks" / f"{cid}.txt").read_text().split(); rr("mark", o, cid, "--quote", " ".join(tt[-8:]), "--gist", "marks this chunk as read now " + uuid.uuid4().hex[:6])
        where = [cid for cid in ids if "4817" in (pathlib.Path(o) / "chunks" / f"{cid}.txt").read_text()][0]; other = [c for c in ids if c != where][0]
        n = d / "n.md"; n.write_text(f"The total was 4817 units ({other}).\n"); r = rr("verify", o, str(n))
        self.assertNotEqual(r.returncode, 0); self.assertIn("not in the chunk(s) you cited", r.stdout); self.assertIn(where, r.stdout.split("It appears in:")[1]); self.assertIn("line 1", r.stdout)
        n.write_text(f"The total was 4817 units ({where}).\n"); self.assertEqual(rr("verify", o, str(n)).returncode, 0)

    def test_verify_warns_when_notes_skip_a_third_and_fails_with_strict(self):
        d = pathlib.Path(tempfile.mkdtemp()); f = d / "s.txt"; f.write_text("\n\n".join(" ".join(f"b{n}x{i}" for i in range(900)) for n in range(6))); o = str(d / "o"); rr("extract", str(f), o)
        import json as _j; ids = [c["id"] for c in _j.loads((pathlib.Path(o) / "ledger.json").read_text())["chunks"]]
        for cid in ids:
            tt = (pathlib.Path(o) / "chunks" / f"{cid}.txt").read_text().split(); rr("mark", o, cid, "--quote", " ".join(tt[-8:]), "--gist", "marks this chunk as read now " + uuid.uuid4().hex[:6])
        n = d / "n.md"; n.write_text(f"Only the start matters ({ids[0]}) and the very end ({ids[-1]}).\n"); r = rr("verify", o, str(n))
        self.assertEqual(r.returncode, 0); self.assertIn("WARN notes cite nothing from the middle third", r.stdout)
        s = rr("verify", o, str(n), "--strict"); self.assertNotEqual(s.returncode, 0); self.assertIn("FAIL notes cite nothing from the middle third", s.stdout)
        n.write_text(" ".join(f"Claim ({c})." for c in ids) + "\n"); self.assertEqual(rr("verify", o, str(n), "--strict").returncode, 0)

    def test_status_is_short_and_limits_has_the_full_list(self):
        from tests.test_elements import make_pdf
        d = pathlib.Path(tempfile.mkdtemp()); pdf = d / "p.pdf"
        from tests.test_elements import filler
        pdf.write_bytes(make_pdf([filler("w", 260)] + [["Figure %d: chart" % k] + filler(f"q{k}x", 60) for k in range(1, 8)]))
        r = rr("extract", str(pdf), str(d / "o")); self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        st = rr("status", str(d / "o")).stdout; self.assertNotIn("Limits of this read", st); self.assertLessEqual(st.count("NOT READ F"), 4); self.assertIn("rtplz limits", st)
        self.assertIn("Limits of this read", rr("limits", str(d / "o")).stdout)

    def test_notes_may_name_unread_items_by_id_or_by_label(self):
        d = pathlib.Path(tempfile.mkdtemp()); f = d / "x.txt"; f.write_text(" ".join(f"w{i}" for i in range(300))); o = str(d / "o")
        from tests.test_elements import make_pdf
        from tests.test_elements import filler
        pdf = d / "p.pdf"; pdf.write_bytes(make_pdf([filler("w", 260), ["Figure 1: chart"] + filler("q", 60)]))
        rr("extract", str(pdf), o)
        import json as _j
        for c in _j.loads((pathlib.Path(o) / "ledger.json").read_text())["chunks"]:
            tt = (pathlib.Path(o) / "chunks" / f"{c['id']}.txt").read_text().split(); rr("mark", o, c["id"], "--quote", " ".join(tt[-8:]), "--gist", "marks this chunk as read now " + uuid.uuid4().hex[:6])
        n = d / "n.md"; n.write_text("Summary (c001).\n\nNot read: F01\n"); self.assertEqual(rr("verify", o, str(n)).returncode, 0)
        n.write_text("Summary (c001).\n\nNot read: Fig 1\n"); self.assertEqual(rr("verify", o, str(n)).returncode, 0)

    def test_help_topics_exist_and_unknown_topic_lists_them(self):
        for topic in ("formats", "quotes", "notes", "limits", "troubleshooting"): self.assertTrue(rr("help", topic).stdout.strip(), topic)
        self.assertIn("topics:", rr("help", "nonsense").stdout)

    def test_skill_file_follows_the_findings_of_the_138k_study(self):
        import re
        sk = (pathlib.Path(__file__).resolve().parents[1] / "readthisplz" / "data" / "SKILL.md").read_text(encoding="utf-8")
        fm = re.match(r"---\n(.*?)\n---\n", sk, re.S).group(1); desc = re.search(r"^description:\s*(.+)$", fm, re.M).group(1); name = re.search(r"^name:\s*(.+)$", fm, re.M).group(1).strip()
        self.assertLessEqual(len(desc), 250); self.assertTrue(desc.startswith("Use when"))                                  # short, trigger first
        self.assertNotIn(f"# {name}", [l.strip() for l in sk.splitlines()])                                                # no H1 that repeats the name
        self.assertLessEqual(len(sk.splitlines()), 40); self.assertNotRegex(sk, r"(/home/|/Users/|C:\\|~/\.claude)")        # short index; no platform paths


    def test_hint_offers_a_clean_phrase_when_the_boundary_text_is_garbled(self):
        d = pathlib.Path(tempfile.mkdtemp()); junk = "<doc>> [S] {x=1} ¡content¿ #1 @@ $$ ^^ 3.4 % w w"
        body = " ".join(f"p{i}" for i in range(300)) + " " + junk + " the quick brown foxes jumped gracefully over lazy sleeping dogs again"
        (d / "g.txt").write_text(body, encoding="utf-8"); o = str(d / "o"); rr("extract", str(d / "g.txt"), o)
        r = rr("mark", o, "c001", "--quote", "p1 p2 p3 p4 p5 p6", "--gist", "head quote refused with a hint here")
        self.assertNotIn("clean phrase", r.stderr); self.assertNotIn("quick brown", r.stderr)         # no quotable run in a refusal
        self.assertEqual(rr("mark", o, "c001", "--quote", "the quick brown foxes jumped gracefully over lazy", "--gist", "the clean phrase is accepted here").returncode, 0)

    def test_status_names_the_hidden_unread_items_in_one_line(self):
        from tests.test_elements import make_pdf, filler
        d = pathlib.Path(tempfile.mkdtemp()); pdf = d / "p.pdf"; pdf.write_bytes(make_pdf([filler("w", 260)] + [["Figure %d: chart" % k] + filler(f"q{k}x", 60) for k in range(1, 8)]))
        rr("extract", str(pdf), str(d / "o")); st = rr("status", str(d / "o")).stdout
        self.assertIn("more NOT READ: Fig", st); self.assertIn("Fig 7", st)

if __name__ == "__main__": unittest.main()
