import os, pathlib, subprocess, sys, tempfile, unittest, json
ROOT = pathlib.Path(__file__).resolve().parents[1]
os.environ["PYTHONPATH"] = str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")   # subprocesses can import the package
CMD = [sys.executable, "-m", "readthisplz"]
CORE = ROOT / "readthisplz" / "core.py"

def rr(*a): return subprocess.run([*CMD, *a], capture_output=True, text=True, encoding="utf-8")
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
            rr("mark", self.o, cid, "--quote", " ".join(t[-8:]), "--gist", "marks this chunk as read now")
        self.assertEqual(rr("verify", self.o).returncode, 0)
    def test_note_with_fake_quote_fails_verify(self):
        for i in range(1, self.n + 1):
            cid = f"c{i:03d}"; t = (pathlib.Path(self.o) / "chunks" / f"{cid}.txt").read_text().split()
            rr("mark", self.o, cid, "--quote", " ".join(t[-8:]), "--gist", "marks this chunk as read now")
        note = self.d / "n.md"; note.write_text('> "a quote that the paper never contained anywhere" (c001)\n')
        self.assertNotEqual(rr("verify", self.o, str(note)).returncode, 0)
    def test_vault_refuses_before_full_coverage(self):
        self.assertNotEqual(rr("vault", self.o, str(self.d / "v")).returncode, 0)

    def _mark_all(self):
        for i in range(1, self.n + 1):
            cid = f"c{i:03d}"; t = (pathlib.Path(self.o) / "chunks" / f"{cid}.txt").read_text().split()
            r = rr("mark", self.o, cid, "--quote", " ".join(t[-8:]), "--gist", "marks this chunk as read now"); assert r.returncode == 0, r.stderr
    def test_out_of_order_mark_is_refused(self):
        t = (pathlib.Path(self.o) / "chunks" / "c002.txt").read_text().split()
        self.assertNotEqual(rr("mark", self.o, "c002", "--quote", " ".join(t[-8:]), "--gist", "skipping ahead is not allowed").returncode, 0)
    def test_invented_number_in_note_fails_and_source_number_passes(self):
        self._mark_all()
        good = self.d / "g.md"; good.write_text("The text lists w0x5 only. Count 249 (c001).\n")
        bad = self.d / "b.md"; bad.write_text("Returns were 41.7% over 90 days (c001).\n")
        self.assertEqual(rr("verify", self.o, str(good)).returncode, 0)
        r = rr("verify", self.o, str(bad)); self.assertNotEqual(r.returncode, 0); self.assertIn("41.7%", r.stdout)
        self.assertEqual(rr("verify", self.o, str(bad), "--allow", "41.7%", "--allow", "90").returncode, 0)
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
            items.append({"id": f"c{i:03d}", "quote": " ".join(t[-8:]), "gist": "batch marked chunk gist ok"})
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

    def test_batch_cannot_skip_a_chunk(self):
        t2 = (pathlib.Path(self.o) / "chunks" / "c002.txt").read_text().split()
        f = pathlib.Path(self.o) / "b.json"
        f.write_text(json.dumps([{"id": "c002", "quote": " ".join(t2[-8:]), "gist": "skipping chunk one is refused"}]))
        self.assertNotEqual(rr("mark-batch", self.o, str(f)).returncode, 0)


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
        self.assertIn("c002: quote under 6 words", r.stderr); self.assertIn("c003: quote is not verbatim", r.stderr)    # both errors, one call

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
        n = pathlib.Path(self.o) / "n.md"; n.write_text("Summary only.\n\nNot read: nothing, 9999 words covered\n")
        for i in range(1, self.n + 1):
            t = (pathlib.Path(self.o) / "chunks" / f"c{i:03d}.txt").read_text().split()
            rr("mark", self.o, f"c{i:03d}", "--quote", " ".join(t[-8:]), "--gist", "marks this chunk as read now")
        self.assertEqual(rr("verify", self.o, str(n)).returncode, 0)

if __name__ == "__main__": unittest.main()
