"""In-process runner. About 100x faster than a subprocess per call. A few smoke tests still use real subprocesses."""
import contextlib, io, json, os, pathlib, sys, tempfile, types, unittest
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from readthisplz import core

Result = types.SimpleNamespace

def run(*args, cache=None, stdin=""):
    """Run `rtplz <args>` in this process. Returns returncode, stdout, stderr."""
    out, err = io.StringIO(), io.StringIO(); code = 0
    old = (sys.argv, sys.stdin, core.CACHE); sys.argv = ["rtplz", *map(str, args)]; sys.stdin = io.StringIO(stdin)
    if cache: core.CACHE = pathlib.Path(cache)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try: core.main()
            except SystemExit as e: code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1); (err.write(str(e.code)) if isinstance(e.code, str) else None)
    finally: sys.argv, sys.stdin, core.CACHE = old
    return Result(returncode=code, stdout=out.getvalue(), stderr=err.getvalue())

class Case(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp()); self.cache = self.d / "cache"
    def rr(self, *a, stdin=""): return run(*a, cache=self.cache, stdin=stdin)
    def doc(self, name, text): p = self.d / name; p.write_text(text, encoding="utf-8"); return str(p)
    def workdir(self, r): return next(l for l in r.stdout.splitlines() if l.startswith("work dir:")).split(None, 2)[-1]
    def mark_all(self, h, gist="this chunk is about widgets here"):
        items = []
        for c in json.loads((pathlib.Path(h) / "ledger.json").read_text())["chunks"]:
            t = (pathlib.Path(h) / "chunks" / f"{c['id']}.txt").read_text(encoding="utf-8").split()
            items.append({"id": c["id"], "quote": " ".join(t[-8:]), "gist": f"{gist} {c['id']}"})
        return self.rr("mark-batch", h, "-", stdin=json.dumps(items))
