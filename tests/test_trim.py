import json, pathlib
try: from tests.helpers import Case
except ImportError: from helpers import Case
from readthisplz import core

PROSE = "word " * 60
def paper(refs):
    return "Title of a Paper\n\n" + ("\n\n".join(" ".join(f"s{n}x{i}" for i in range(200)) for n in range(6))) + "\n\n" + refs

class SplitRefs(Case):
    def test_heading_cuts_the_reference_list_and_keeps_the_body(self):
        body, refs = core.split_refs(paper("References\n\n" + "\n".join(f"[{i}] A. Author, Some title of a work, Journal {i}, 20{i:02d}. pages and more words here" for i in range(1, 25))))
        self.assertIn("s5x199", body); self.assertNotIn("Journal", body); self.assertTrue(refs.startswith("References"))

    def test_numbered_entries_without_a_heading_are_cut_at_entry_one(self):
        body, refs = core.split_refs(paper("\n".join(f"[{i}] A. Author, Some title of a work, Journal {i}, 20{i:02d}. pages and more words here" for i in range(1, 30))))
        self.assertTrue(refs.startswith("[1] ")); self.assertNotIn("[1]", body)

    def test_a_word_references_inside_a_sentence_is_not_a_heading(self):
        text = paper("")
        self.assertEqual(core.split_refs(text + "\nSee the references in the appendix for more " * 3), (text + "\nSee the references in the appendix for more " * 3, ""))

    def test_a_short_tail_is_not_cut(self):
        t = paper("References\n\n[1] only one short entry here")
        self.assertEqual(core.split_refs(t), (t, ""))

    def test_a_references_heading_in_the_first_half_is_not_cut(self):
        t = "Intro words " * 30 + "\n\nReferences\n\n" + "entry words here and more " * 400
        self.assertEqual(core.split_refs(t), (t, ""))

    def test_the_last_heading_wins(self):
        mid = "\n\nBibliography\n\n" + "see also the later section for more " * 20 + "\n\n"
        body, refs = core.split_refs("Intro words " * 600 + mid + "Closing words here " * 80 + "\n\nReferences\n\n" + "Author, Title, Journal, 2020. " * 40)
        self.assertTrue(refs.startswith("References")); self.assertIn("Bibliography", body)

    def test_fewer_than_five_numbered_entries_are_not_cut(self):
        t = paper("\n".join(f"[{i}] " + "Author, a long title with many words, Journal, 2020, pages. " * 6 for i in range(1, 4)))
        self.assertEqual(core.split_refs(t), (t, ""))

    def test_numbered_entries_must_start_at_one(self):
        t = paper("\n".join(f"[{i}] A. Author, Some title of a work, Journal {i}, 20{i:02d}. pages and more words here" for i in range(2, 30)))
        self.assertEqual(core.split_refs(t), (t, ""))

    def test_extract_names_the_skipped_list_and_refs_read_keeps_it(self):
        f = self.doc("p.txt", paper("References\n\n" + "\n".join(f"[{i}] A. Author, Some title of a work, Journal {i}, 20{i:02d}. pages and more words here" for i in range(1, 25))))
        r = self.rr("extract", f); h = self.workdir(r)
        self.assertEqual(r.returncode, 0, r.stderr); lim = self.rr("limits", h).stdout
        self.assertIn("Reference list", lim); self.assertIn("extract --force --refs read", self.rr("status", h).stdout + self.rr("verify", h).stdout + lim + json.dumps(json.loads((pathlib.Path(h) / "ledger.json").read_text())["elements"]))
        joined = " ".join((pathlib.Path(h) / "chunks" / c).read_text() for c in sorted(p.name for p in (pathlib.Path(h) / "chunks").iterdir()))
        self.assertNotIn("Journal", joined)
        r2 = self.rr("extract", f, "--force", "--refs", "read"); h2 = self.workdir(r2)
        joined2 = " ".join(p.read_text() for p in (pathlib.Path(h2) / "chunks").iterdir())
        self.assertIn("Journal 24", joined2)

    def test_verify_demands_the_reference_list_be_named_under_not_read(self):
        f = self.doc("p.txt", paper("References\n\n" + "\n".join(f"[{i}] A. Author, Some title of a work, Journal {i}, 20{i:02d}. pages and more words here" for i in range(1, 25))))
        h = self.workdir(self.rr("extract", f)); self.mark_all(h)
        n = self.d / "n.md"; n.write_text("Notes. The paper has six paragraphs (c001).\n", encoding="utf-8")
        r = self.rr("verify", h, str(n)); self.assertEqual(r.returncode, 1); self.assertIn("Reference list", r.stderr + r.stdout)
        n.write_text("Notes (c001).\n\nNot read: Reference list\n", encoding="utf-8")
        self.assertEqual(self.rr("verify", h, str(n)).returncode, 0)

TABLE = """  Table 1: Results for three systems.

  System        Score    Cost
  Alpha         0.91     12

  Beta          0.88     9


  Gamma         0.80     7



  We now discuss the results in detail here, because they show that the first system is the best one overall.
  More prose that follows the table and must not be included in the table chunk at all.
"""

class TableSlice(Case):
    def test_slice_starts_at_the_caption_and_ends_before_the_prose_after_the_gap(self):
        t = core.table_slice("  Preamble prose line that comes before.\n\n" + TABLE, "Table 1")
        self.assertTrue(t.lstrip().startswith("Table 1: Results")); self.assertIn("Gamma", t); self.assertNotIn("We now discuss", t); self.assertNotIn("Preamble", t)

    def test_blank_lines_inside_the_table_do_not_end_it(self):
        self.assertIn("Beta          0.88     9", core.table_slice(TABLE, "Table 1"))

    def test_two_blank_lines_inside_a_table_do_not_end_it_when_the_next_line_is_a_row(self):
        self.assertIn("Gamma         0.80     7", core.table_slice(TABLE, "Table 1"))

    def test_next_caption_ends_the_slice(self):
        t = core.table_slice("  Table 1: First one.\n  a    1    2\n  b    3    4\n  Table 2: Second one.\n  c    5    6\n", "Table 1")
        self.assertIn("b    3    4", t); self.assertNotIn("Table 2", t)

    def test_a_short_single_spaced_line_after_the_gap_does_not_end_the_table(self):
        t = core.table_slice("  Table 1: X.\n  a    1\n\n\n  note: total 5\n", "Table 1")
        self.assertIn("note: total 5", t)

    def test_a_wide_spaced_row_of_many_cells_after_the_gap_does_not_end_the_table(self):
        t = core.table_slice("  Table 1: X.\n  a    1\n\n\n  r1    r2    r3    r4    r5    r6    r7    r8    r9\n", "Table 1")
        self.assertIn("r9", t)

    def test_one_blank_line_before_prose_does_not_end_the_table(self):
        t = core.table_slice("  Table 1: X.\n  a    1\n\n  this line has eight plain words in a row here ok\n", "Table 1")
        self.assertIn("eight plain words", t)

    def test_gaps_are_counted_in_a_row_not_across_rows(self):
        t = core.table_slice("  Table 1: X.\n  a    1\n\n  b    2\n\n  this line has eight plain words in a row here ok\n", "Table 1")
        self.assertIn("eight plain words", t)

    def test_a_caption_below_its_table_brings_the_rows_above_it(self):
        raw = "  Some prose line that is long enough to count as a sentence of the body text.\n\n\n  Tier       Range       N\n  Top        0.9-1.0     12\n  Mid        0.4-0.8     30\n  Low        0.0-0.3     50\n\n  Table 2: Tiers with their ranges.\n\n\n  Footer line\n"
        t = core.table_slice(raw, "Table 2")
        self.assertIn("Top        0.9-1.0     12", t); self.assertIn("Low        0.0-0.3     50", t); self.assertIn("Table 2: Tiers", t); self.assertNotIn("Some prose line", t)

    def test_rows_above_a_caption_that_has_its_own_rows_below_are_not_pulled_in(self):
        raw = "  Rows of an earlier thing    1    2\n\n  Table 1: X.\n  a    1\n  b    2\n  c    3\n"
        self.assertNotIn("earlier thing", core.table_slice(raw, "Table 1"))

    def test_the_walk_up_stops_at_the_caption_of_the_table_above(self):
        raw = "  Table 1: First.\n  a    1\n  b    2\n  c    3\n\n  Tier       Range       N\n  Top        0.9-1.0     12\n  Low        0.0-0.3     50\n\n  Table 2: Tiers.\n"
        t = core.table_slice(raw, "Table 2")
        self.assertIn("Top        0.9-1.0", t); self.assertNotIn("Table 1", t)

    def test_missing_caption_returns_none(self):
        self.assertIsNone(core.table_slice(TABLE, "Table 7"))

if __name__ == "__main__":
    import unittest; unittest.main()

class MarkGuards(Case):
    def setUp(self):
        super().setUp()
        end = "the closing sentence of every section reads exactly the same way here"
        paras = [" ".join(f"s{n}x{i}" for i in range(280)) + " " + end for n in range(6)]
        self.h = self.workdir(self.rr("extract", self.doc("same.txt", "Title Here\n\n" + "\n\n".join(paras))))
        self.q = "closing sentence of every section reads exactly the same way here"

    def test_a_quote_already_used_for_another_chunk_is_refused_with_that_reason(self):
        ok = self.rr("mark", self.h, "c001", "--quote", self.q, "--gist", "the first chunk uses this quote")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        r = self.rr("mark", self.h, "c002", "--quote", self.q, "--gist", "the second chunk reuses this quote")
        self.assertEqual(r.returncode, 1); self.assertIn("already used for another chunk", r.stderr)

    def test_a_gist_under_five_words_is_refused_with_that_reason(self):
        r = self.rr("mark", self.h, "c001", "--quote", self.q, "--gist", "too short")
        self.assertEqual(r.returncode, 1); self.assertIn("gist too short", r.stderr)
