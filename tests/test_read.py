import json, pathlib, subprocess, sys, os
try: from tests.helpers import Case, ROOT
except ImportError: from helpers import Case, ROOT

def body(tag, paras=5): return "\n\n".join(" ".join(f"{tag}{n}x{i}" for i in range(250)) for n in range(paras))
TITLE = "On the Convexity of Widget Markets\n\nAbstract. We study widgets.\n\n"

class ReadOnce(Case):
    def test_first_read_shows_the_chunks_and_tells_how_to_mark_them(self):
        f = self.doc("paper.txt", TITLE + body("a"))
        r = self.rr("read", f)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("--- c001 (", r.stdout); self.assertIn("a0x0 ", r.stdout); self.assertIn("mark-batch", r.stdout)
        self.assertNotIn("ALREADY READ", r.stdout)

    def test_batch_stops_at_the_character_budget_and_next_call_continues(self):
        from readthisplz import core
        old = core.BATCH_CHARS; core.BATCH_CHARS = 100
        try:
            f = self.doc("p.txt", TITLE + body("a", 8)); r = self.rr("read", f)
            shown = [l for l in r.stdout.splitlines() if l.startswith("--- c0") and "END" not in l]
            self.assertEqual(len(shown), 1, "budget below one chunk still shows exactly one chunk")
            n_chunks = len(json.loads((self.cache / os.listdir(self.cache)[0] / "ledger.json").read_text())["chunks"])
            self.assertGreater(n_chunks, 1)
        finally: core.BATCH_CHARS = old

    def test_after_the_last_mark_the_digest_is_saved_and_the_source_is_not_shown_again(self):
        f = self.doc("paper.txt", TITLE + body("a")); h = self.workdir(self.rr("extract", f))
        m = self.mark_all(h)
        self.assertEqual(m.returncode, 0, m.stderr); self.assertIn("ALL CHUNKS MARKED", m.stdout)
        self.assertTrue((pathlib.Path(h) / "digest.md").exists())
        r = self.rr("read", f)
        self.assertIn("ALREADY READ. Do not read this source again.", r.stdout)
        self.assertIn("Convexity of Widget Markets", r.stdout); self.assertIn("c001: this chunk is about widgets here c001", r.stdout)
        self.assertNotIn("a0x0 a0x1", r.stdout, "the digest must not carry the source text")

    def test_digest_is_far_smaller_than_the_source(self):
        f = self.doc("paper.txt", TITLE + body("a", 40)); h = self.workdir(self.rr("extract", f)); self.mark_all(h)
        digest = (pathlib.Path(h) / "digest.md").read_text(encoding="utf-8")
        self.assertLess(len(digest), len(pathlib.Path(f).read_text()) // 20)

    def test_digest_command_refuses_a_partly_read_source_and_names_the_count(self):
        f = self.doc("paper.txt", TITLE + body("a")); h = self.workdir(self.rr("extract", f))
        r = self.rr("digest", f)
        self.assertEqual(r.returncode, 1); self.assertIn("read 0/", r.stderr)

    def test_digest_command_works_by_hash_prefix_and_by_path(self):
        f = self.doc("paper.txt", TITLE + body("a")); h = self.workdir(self.rr("extract", f)); self.mark_all(h)
        by_path = self.rr("digest", f); by_hash = self.rr("digest", pathlib.Path(h).name[:8])
        self.assertEqual(by_path.returncode, 0, by_path.stderr); self.assertEqual(by_path.stdout, by_hash.stdout)

    def test_changed_bytes_start_a_new_read_and_the_old_digest_is_untouched(self):
        f = self.doc("paper.txt", TITLE + body("a")); h = self.workdir(self.rr("extract", f)); self.mark_all(h)
        g = self.doc("paper.txt", TITLE + body("b"))
        r = self.rr("read", g)
        self.assertNotIn("ALREADY READ", r.stdout); self.assertIn("b0x0", r.stdout)
        self.assertEqual(len(os.listdir(self.cache)), 2)

    def test_skill_md_is_short_and_names_the_one_entry_point(self):
        t = (ROOT / "readthisplz" / "data" / "SKILL.md").read_text(encoding="utf-8")
        self.assertLess(len(t.split()), 330); self.assertIn("rtplz read <source>", t); self.assertIn("ALREADY READ", t)

    def test_real_subprocess_smoke(self):
        f = self.doc("paper.txt", TITLE + body("a")); env = {**os.environ, "RR_CACHE": str(self.cache), "PYTHONPATH": str(ROOT)}
        r = subprocess.run([sys.executable, "-m", "readthisplz", "read", f], capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("--- c001 (", r.stdout)

if __name__ == "__main__":
    import unittest; unittest.main()
