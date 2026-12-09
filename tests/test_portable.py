import json, os, pathlib, subprocess, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
os.environ["PYTHONPATH"] = str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")
CMD = [sys.executable, "-m", "readthisplz"]

class P(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp())
        self.env = {**os.environ, "RR_CACHE": str(self.d / "cache"), "HOME": str(self.d / "home"), "USERPROFILE": str(self.d / "home"), "PYTHONIOENCODING": "cp1252"}
    def rr(self, *a): return subprocess.run([*CMD, *a], capture_output=True, text=True, encoding="utf-8", env=self.env)

    def test_install_writes_skill_and_command_under_home_and_nothing_else(self):
        r = self.rr("install"); self.assertEqual(r.returncode, 0, r.stderr)
        home = self.d / "home" / ".claude"
        self.assertTrue((home / "skills" / "readthisplz" / "SKILL.md").read_text(encoding="utf-8").startswith("---\nname: readthisplz"))
        self.assertIn("readthisplz", (home / "commands" / "rtplz.md").read_text(encoding="utf-8"))
        self.assertIn("readthisplz", (home / "commands" / "plzreadthis.md").read_text(encoding="utf-8")); self.assertIn("plzreadthis", (home / "commands" / "plzreadthis.md").read_text(encoding="utf-8"))
        self.assertEqual(sorted(p.name for p in (self.d / "home").iterdir()), [".claude"])

    def test_install_to_other_agent_dir_writes_only_the_skill_file(self):
        r = self.rr("install", "--to", str(self.d / "agentskills")); self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([p.name for p in (self.d / "agentskills" / "readthisplz").iterdir()], ["SKILL.md"])

    def test_install_per_agent_writes_only_to_that_agents_folder(self):
        expect = {"agents": ".agents/skills", "codex": ".agents/skills", "gemini": ".gemini/skills", "cursor": ".cursor/skills"}
        for agent, rel in expect.items():
            home = self.d / agent; env = {**self.env, "HOME": str(home), "USERPROFILE": str(home)}
            r = subprocess.run([*CMD, "install", "--agent", agent], capture_output=True, text=True, encoding="utf-8", env=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            f = home.joinpath(*rel.split("/")) / "readthisplz" / "SKILL.md"
            self.assertTrue(f.read_text(encoding="utf-8").startswith("---\nname: readthisplz"), agent)
            self.assertIn("NOT tested inside", r.stdout)
            top = sorted(p.name for p in home.iterdir()); self.assertEqual(top, [rel.split("/")[0]], agent)   # nothing else created

    def test_installed_skill_text_calls_rtplz_not_a_script_path(self):
        t = (ROOT / "readthisplz" / "data" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("`rtplz`", t); self.assertNotIn("scripts/rr.py", t); self.assertNotIn("python3 <skill", t)

    def test_doctor_runs_and_names_every_tool(self):
        r = self.rr("doctor"); self.assertIn(r.returncode, (0, 1))
        for tool in ("pdftotext", "pdfinfo", "pdffonts", "pdftoppm", "Python"): self.assertIn(tool, r.stdout)

    def test_doctor_with_no_tools_on_path_prints_install_steps_and_exits_1(self):
        env = {**self.env, "PATH": str(self.d)}                                  # nothing on PATH
        r = subprocess.run([sys.executable, "-m", "readthisplz", "doctor"], capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertEqual(r.returncode, 1); self.assertIn("MISSING", r.stdout); self.assertIn("poppler", r.stdout)

    def test_extract_without_poppler_gives_a_friendly_message_not_a_traceback(self):
        f = self.d / "x.pdf"; f.write_bytes(b"%PDF-1.4 not really")
        env = {**self.env, "PATH": str(self.d)}
        r = subprocess.run([sys.executable, "-m", "readthisplz", "extract", str(f)], capture_output=True, text=True, encoding="utf-8", env=env)
        self.assertNotEqual(r.returncode, 0); self.assertIn("rtplz doctor", r.stderr); self.assertNotIn("Traceback", r.stderr)

    def test_unicode_survives_extract_mark_vault_even_with_a_cp1252_console(self):
        words = " ".join(f"词{i}" for i in range(260)) + " the author’s model élève naïve — done \U0001F600 end"
        f = self.d / "u.txt"; f.write_text(words, encoding="utf-8")
        r = self.rr("extract", str(f)); self.assertEqual(r.returncode, 0, r.stderr)
        h = pathlib.Path(self.env["RR_CACHE"]) / [l for l in r.stdout.splitlines() if l.startswith("work dir:")][0].split(os.sep)[-1]
        t = (h / "chunks" / "c001.txt").read_text(encoding="utf-8").split()
        m = self.rr("mark", str(h), "c001", "--quote", " ".join(t[-7:]), "--gist", "unicode text was read and marked fine"); self.assertEqual(m.returncode, 0, m.stderr)
        v = self.rr("vault", str(h), str(self.d / "vault"), "--keywords", "a:b,what?/who,plain"); self.assertEqual(v.returncode, 0, v.stderr)
        names = sorted(p.name for p in (self.d / "vault" / "Keywords").iterdir())
        self.assertEqual(names, ["a-b.md", "plain.md", "what--who.md"])        # no ':' '?' '/' in file names
        self.assertTrue((self.d / "vault" / "Papers" / "u.md").exists())

    def test_ledger_files_use_unix_newlines_on_every_os(self):
        f = self.d / "n.txt"; f.write_text(" ".join(f"w{i}" for i in range(300)), encoding="utf-8")
        r = self.rr("extract", str(f)); h = pathlib.Path(self.env["RR_CACHE"]) / [l for l in r.stdout.splitlines() if l.startswith("work dir:")][0].split(os.sep)[-1]
        self.assertNotIn(b"\r\n", (h / "ledger.json").read_bytes())

    def test_version_flag(self):
        self.assertRegex(self.rr("--version").stdout, r"rtplz \d+\.\d+\.\d+")

if __name__ == "__main__": unittest.main()
