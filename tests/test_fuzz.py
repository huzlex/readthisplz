"""Fuzz and property tests for the proof rules. Fixed seeds: a failure reproduces.
1. Every honest quote (a window of the last third) is accepted.   2. No invented quote is accepted.
3. Odd JSON never crashes mark-batch.                              4. Any single edit of a marked ledger or chunk makes verify fail."""
import json, os, pathlib, random, string
try: from tests.helpers import Case, cli
except ImportError: from helpers import Case, cli

WORDS = ["ledger", "pipeline", "settlement", "tolerance", "archive", "retention", "escalation", "analyst", "invoice", "mismatch", "threshold", "reconcile", "queue", "batch", "audit", "correction"]

def doc(rng, paras=6, size=330):
    return "\n\n".join(" ".join(rng.choice(WORDS) + str(rng.randrange(40)) if rng.random() < .3 else rng.choice(WORDS) for _ in range(size)) for _ in range(paras))

class Fuzz(Case):
    def setUp(self):
        super().setUp(); self.env = {**os.environ, "RR_CACHE": str(self.cache), "RR_GIST_CHECK": "off"}
    def chunks(self, h): return sorted((pathlib.Path(h) / "chunks").glob("c*.txt"))
    def make(self, seed):
        rng = random.Random(seed); self.f = self.doc(f"f{seed}.txt", doc(rng)); return rng, self.workdir(cli(["extract", self.f], env=self.env))

    def test_every_honest_window_of_the_last_third_is_accepted(self):
        for seed in range(6):
            rng, h = self.make(seed)
            for c in self.chunks(h):
                w = c.read_text().split(); k = len(w) * 2 // 3; i = rng.randrange(k, len(w) - 8); q = " ".join(w[i:i + 8])
                r = cli(["mark", h, c.stem, "--quote", q, "--gist", f"gist {c.stem} seed {seed} words here"], env=self.env)
                if len("".join(ch for ch in q if ch.isalnum())) >= 16: self.assertEqual(r.returncode, 0, (seed, c.stem, q, r.stderr))

    def test_no_invented_quote_is_accepted(self):
        for seed in range(6):
            rng, h = self.make(seed); inv = lambda: " ".join("".join(rng.choice(string.ascii_lowercase) for _ in range(rng.randrange(3, 9))) for _ in range(rng.randrange(6, 14)))
            for c in self.chunks(h):
                for _ in range(8): self.assertEqual(cli(["mark", h, c.stem, "--quote", inv(), "--gist", "an invented quote must fail here"], env=self.env).returncode, 1)

    def test_odd_json_never_crashes_mark_batch(self):
        rng, h = self.make(1); odd = ["", "null", "1", "[]", "{}", "[[]]", "[null]", '[{"id": 1}]', '[{"id": "c001"}]', '[{"id": "c001", "quote": null, "gist": null}]',
                                      '[{"id": "c001", "quote": {"a": 1}, "gist": []}]', '{"id": "c001"}', "[" * 50, '[{"id": "' + "c" * 5000 + '"}]', '["c001"]', "\x00", '[{"id": "c001", "quote": "\ud800", "gist": "x"}]']
        for body in odd:
            r = cli(["mark-batch", h, "-"], env=self.env, input=body); self.assertNotIn("Traceback", r.stderr, body[:40]); self.assertIn(r.returncode, (0, 1), body[:40])

    def test_every_single_edit_after_marking_makes_verify_fail(self):
        rng, h = self.make(2); n = self.d / "n.md"
        for c in self.chunks(h):
            w = c.read_text().split(); self.assertEqual(cli(["mark", h, c.stem, "--quote", " ".join(w[-8:]), "--gist", f"gist for {c.stem} words here"], env=self.env).returncode, 0)
        n.write_text("A claim (c001).\n"); self.assertEqual(cli(["verify", h, str(n), "--source", self.f], env=self.env).returncode, 0)
        led, meta = pathlib.Path(h) / "ledger.json", pathlib.Path(h) / "meta.json"; L, M = led.read_text(), meta.read_text(); c1 = self.chunks(h)[0]; C = c1.read_text()
        def edit_ledger(f): d = json.loads(L); f(d); led.write_text(json.dumps(d))
        def edit_meta(f): d = json.loads(M); f(d); meta.write_text(json.dumps(d))
        edits = {
            "quote": lambda: edit_ledger(lambda d: d["chunks"][0].__setitem__("quote", "words that are not in the chunk anywhere at all")),
            "quote dot": lambda: edit_ledger(lambda d: d["chunks"][0].__setitem__("quote", ".")),
            "gist placeholder": lambda: edit_ledger(lambda d: d["chunks"][0].__setitem__("gist", "placeholder")),
            "drop a chunk": lambda: edit_ledger(lambda d: d["chunks"].pop()),
            "empty chunks": lambda: edit_ledger(lambda d: d.__setitem__("chunks", [])),
            "decoy id": lambda: edit_ledger(lambda d: d["chunks"][0].__setitem__("id", "../x")),
            "words": lambda: edit_ledger(lambda d: d["chunks"][0].__setitem__("words", 1)),
            "chunk text": lambda: c1.write_text(C + " extra"),
            "chunk text + hash": lambda: (c1.write_text(C + " extra"), edit_meta(lambda d: d["chunk_sha"].__setitem__(c1.stem, __import__("hashlib").sha256(c1.read_bytes()).hexdigest()[:16]))),
            "no opts": lambda: edit_meta(lambda d: d.pop("opts")),
            "no chunk_sha": lambda: edit_meta(lambda d: d.pop("chunk_sha")),
            "source gone": lambda: edit_meta(lambda d: d.__setitem__("source", "/nonexistent/x.txt")),
            "source sha": lambda: edit_meta(lambda d: d.__setitem__("sha256", "0" * 64)),
        }
        for name, do in edits.items():
            led.write_text(L); meta.write_text(M); c1.write_text(C); do()
            r = cli(["verify", h, str(n), "--source", self.f], env=self.env); self.assertNotEqual(r.returncode, 0, f"edit '{name}' still verified"); self.assertNotIn("VERIFIED", r.stdout, name)
