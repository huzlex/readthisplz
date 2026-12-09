import json, os, pathlib, subprocess, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
os.environ["PYTHONPATH"] = str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")   # subprocesses can import the package
CMD = [sys.executable, "-m", "readthisplz"]
CORE = ROOT / "readthisplz" / "core.py"

def body(tag): return "\n\n".join(" ".join(f"{tag}{n}x{i}" for i in range(250)) for n in range(5))
TITLE = "On the Convexity of Widget Markets\n\nAbstract. We study widgets.\n\n"

class C(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp()); self.cache = self.d / "cache"
        self.env = {**os.environ, "RR_CACHE": str(self.cache)}
    def rr(self, *a): return subprocess.run([*CMD, *a], capture_output=True, text=True, encoding="utf-8", env=self.env)
    def paper(self, name, text): p = self.d / name; p.write_text(text); return str(p)
    def read_all(self, f):
        r = self.rr("extract", f); self.assertEqual(r.returncode, 0, r.stderr)
        h = [l for l in r.stdout.splitlines() if l.startswith("work dir:")][0].split()[-1]
        for c in json.loads((pathlib.Path(h) / "ledger.json").read_text())["chunks"]:
            t = (pathlib.Path(h) / "chunks" / f"{c['id']}.txt").read_text().split()
            m = self.rr("mark", h, c["id"], "--quote", " ".join(t[-8:]), "--gist", f"this chunk is about convexity {c['id']}"); self.assertEqual(m.returncode, 0, m.stderr)
        return h

    def test_new_then_cached_then_changed(self):
        f = self.paper("w.txt", TITLE + body("a"))
        self.assertIn("NEW", self.rr("check", f).stdout)
        self.read_all(f)
        out = self.rr("check", f).stdout; self.assertIn("CACHED-COMPLETE", out); self.assertIn("Do not re-read", out)
        g = self.paper("w_v2.txt", TITLE + body("b"))                       # same title, different bytes
        out = self.rr("check", g).stdout
        self.assertIn("NEW", out); self.assertIn("SAME-TITLE, DIFFERENT BYTES", out)

    def test_renamed_copy_hits_the_cache(self):
        f = self.paper("w.txt", TITLE + body("a")); self.read_all(f)
        g = self.paper("totally_other_name.txt", TITLE + body("a"))
        self.assertIn("CACHED-COMPLETE", self.rr("check", g).stdout)

    def test_second_extract_of_same_bytes_is_refused(self):
        f = self.paper("w.txt", TITLE + body("a")); self.read_all(f)
        self.assertNotEqual(self.rr("extract", f).returncode, 0)

    def test_recall_finds_read_chunks_and_not_unread(self):
        f = self.paper("w.txt", TITLE + body("a")); self.read_all(f)
        self.assertIn("about convexity", self.rr("recall", "convexity").stdout)
        u = self.paper("u.txt", "Unread Paper About Zebras Here\n\n" + body("z")); self.rr("extract", u)
        self.assertIn("NO MATCH", self.rr("recall", "zebras").stdout)

    def test_version_hints_are_labelled_with_location_and_v3_text_is_ignored(self):
        f = self.paper("w_v1.2.txt", "Widgets on Uniswap V3 pools, revised 2 March 2026\n\n" + body("a"))
        out = self.rr("check", f).stdout
        self.assertIn("[filename]", out); self.assertIn("2 March 2026 [text-start]", out); self.assertNotIn("V3 [", out)

    def test_hash_prefix_resolves_for_status(self):
        f = self.paper("w.txt", TITLE + body("a")); h = self.read_all(f)
        self.assertEqual(self.rr("status", pathlib.Path(h).name[:6]).returncode, 0)

    def test_scan_groups_versions_and_marks_cached(self):
        a = self.paper("w.txt", TITLE + body("a")); self.paper("w_final.txt", TITLE + body("b")); self.read_all(a)
        out = self.rr("scan", str(self.d)).stdout
        self.assertIn("2 DIFFERENT VERSIONS", out); self.assertIn("[CACHED", out); self.assertIn("NEW", out)

    def rr_in(self, cwd, *a): return subprocess.run([*CMD, *a], capture_output=True, text=True, encoding="utf-8", env=self.env, cwd=cwd)
    def test_name_without_extension_finds_the_file(self):
        self.paper("my-paper.txt", TITLE + body("a"))
        r = self.rr_in(self.d, "check", "my-paper"); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("NEW", r.stdout)
    def test_partial_name_matches_when_unique(self):
        self.paper("widget-study-final.txt", TITLE + body("a"))
        self.assertEqual(self.rr_in(self.d, "check", "widget").returncode, 0)
    def test_ambiguous_name_is_refused_and_listed(self):
        self.paper("widget-1.txt", TITLE + body("a")); self.paper("widget-2.txt", TITLE + body("b"))
        r = self.rr_in(self.d, "check", "widget"); self.assertNotEqual(r.returncode, 0); self.assertIn("widget-1.txt", r.stderr)
    def test_exact_stem_beats_partial(self):
        self.paper("widget.txt", TITLE + body("a")); self.paper("widget-old.txt", TITLE + body("b"))
        self.assertEqual(self.rr_in(self.d, "check", "widget").returncode, 0)
    def test_missing_name_is_refused(self):
        self.assertNotEqual(self.rr_in(self.d, "check", "nothing-like-this-zzz").returncode, 0)

if __name__ == "__main__": unittest.main()
