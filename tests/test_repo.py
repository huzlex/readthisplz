try: from tests.helpers import cli
except ImportError: from helpers import cli
import json, os, pathlib, shutil, subprocess, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
os.environ["PYTHONPATH"] = str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")
CMD = [sys.executable, "-m", "readthisplz"]
FAKE_KEY = "sk-ant-" + "A1b2C3d4E5f6G7h8I9j0K1l2"          # built at runtime: never a literal secret in this repo
def words(tag, n=120): return " ".join(f"{tag}{i}" for i in range(n))

class R(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp()); self.repo = self.d / "myrepo"; self.repo.mkdir()
        self.env = {**os.environ, "RR_CACHE": str(self.d / "cache")}
    def w(self, rel, text, binary=False):
        p = self.repo / rel; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text) if binary else p.write_text(text, encoding="utf-8")
    def rr(self, *a, env=None): return cli([*a], env=env or self.env)
    def build(self, git=False):
        self.w("README.md", "# My Repo\n" + words("readme")); self.w("pyproject.toml", "[project]\nname='x'\n" + words("manifest", 40))
        self.w("src/app.py", "def main():\n    return 1\n" + words("src", 120)); self.w("tests/test_app.py", "def test():\n    pass\n" + words("tst", 60))
        self.w("docs/guide.md", words("guide", 60)); self.w("package-lock.json", '{"lock": true}'); self.w("node_modules/dep/index.js", "x=1")
        self.w("logo.png", b"\x89PNG\r\n\x1a\n\x00\x00", binary=True); self.w("blob.bin", b"\x00\x01\x02" * 100, binary=True)
        self.w(".env", f"API_KEY={FAKE_KEY}\n"); self.w("src/config.py", f'TOKEN = "{FAKE_KEY}"\nname = "ok"\n' + words("cfg", 50))
        if git:
            self.w(".gitignore", "ignored.txt\n"); self.w("ignored.txt", words("ignoredcontent", 80))
            for c in (["init", "-q"], ["add", "-A"]): subprocess.run(["git", "-C", str(self.repo), *c], capture_output=True)
    def read(self):
        r = self.rr("extract", str(self.repo)); self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        h = pathlib.Path(self.env["RR_CACHE"]) / [l for l in r.stdout.splitlines() if l.startswith("work dir:")][0].split("work dir:")[1].strip().replace(chr(92), "/").split("/")[-1]
        return r.stdout, "\n".join((h / "chunks" / f"{c['id']}.txt").read_text(encoding="utf-8") for c in json.loads((h / "ledger.json").read_text())["chunks"]), h

    def test_folder_is_one_document_in_importance_order(self):
        self.build(); out, t, h = self.read()
        order = [t.index(x) for x in ("=== README.md", "=== pyproject.toml", "=== docs/guide.md", "=== src/app.py", "=== tests/test_app.py")]
        self.assertEqual(order, sorted(order)); self.assertIn("[REPOSITORY myrepo:", t)

    def test_secret_files_and_secret_values_never_reach_the_text(self):
        self.build(); out, t, h = self.read()
        self.assertNotIn(FAKE_KEY, t); self.assertNotIn("API_KEY=", t); self.assertIn('[REDACTED possible secret]', t); self.assertNotIn('TOKEN = ', t); self.assertIn('name = "ok"', t)
        allfiles = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in h.rglob("*") if p.is_file()); self.assertNotIn(FAKE_KEY, allfiles)   # not in ledger/meta either
        self.assertIn("Secret-looking files", out); self.assertIn("Possible secrets redacted x1", out)

    def test_generated_binary_image_and_dependency_files_are_listed_not_read(self):
        self.build(); out, t, _ = self.read()
        for gone in ("lock\": true", "x=1", "PNG"): self.assertNotIn(gone, t)
        for listed in ("Images x1", "Generated files (lock, minified, map) x1", "Other or binary files x1"): self.assertIn(listed, out)

    def test_git_ignore_rules_are_honoured_and_the_hash_follows_content(self):
        if not shutil.which("git"): self.skipTest("git not installed")
        self.build(git=True); out, t, _ = self.read(); self.assertNotIn("ignoredcontent", t)
        first = self.rr("check", str(self.repo)).stdout; self.assertIn("CACHED-PARTIAL", first)
        self.w("src/app.py", "def main():\n    return 2\n"); self.assertIn("NEW", self.rr("check", str(self.repo)).stdout)       # a changed file = a changed hash

    def test_verify_demands_the_skipped_items_are_named(self):
        self.build(); out, t, h = self.read()
        for c in json.loads((h / "ledger.json").read_text())["chunks"]:
            tt = (h / "chunks" / f"{c['id']}.txt").read_text(encoding="utf-8").split()
            self.assertEqual(self.rr("mark", str(h), c["id"], "--quote", " ".join(tt[-7:]), "--gist", "marks this repo chunk as read now").returncode, 0)
        n = self.d / "n.md"; n.write_text("Summary only.\n"); bad = self.rr("verify", str(h), str(n)); self.assertNotEqual(bad.returncode, 0); self.assertIn("Possible secrets redacted", bad.stdout)

    def test_oversized_repo_is_refused_with_the_limit_named(self):
        self.build(); r = self.rr("extract", str(self.repo), env={**self.env, "RR_MAX_WORDS": "100"})
        self.assertNotEqual(r.returncode, 0); self.assertIn("limit 100", r.stderr); self.assertIn("fake coverage", r.stderr)

    def test_scan_lists_a_repo_as_one_unit_and_does_not_flood(self):
        self.build(git=True) if shutil.which("git") else self.build()
        (self.d / "paper.txt").write_text(words("paper", 100)); out = self.rr("scan", str(self.d)).stdout
        if shutil.which("git"): self.assertIn("[REPO ]", out)
        self.assertIn("paper.txt", out); self.assertNotIn("app.py", out)

if __name__ == "__main__": unittest.main()
