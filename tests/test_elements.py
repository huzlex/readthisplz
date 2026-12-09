try: from tests.helpers import cli
except ImportError: from helpers import cli
import importlib.util, json, os, pathlib, subprocess, sys, tempfile, unittest

def load_core_module():
    spec = importlib.util.spec_from_file_location("rrcore", pathlib.Path(__file__).resolve().parents[1] / "readthisplz" / "core.py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
ROOT = pathlib.Path(__file__).resolve().parents[1]
os.environ["PYTHONPATH"] = str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")   # subprocesses can import the package
CMD = [sys.executable, "-m", "readthisplz"]
SCRIPT = ROOT / "readthisplz" / "core.py"
import types


def make_pdf(pages):
    """Smallest valid multi-page PDF with real extractable text. pages = list of list-of-lines."""
    objs = []
    def add(b): objs.append(b); return len(objs)
    add(b"<< /Type /Catalog /Pages 2 0 R >>"); add(b"")            # 1, 2 patched below
    font = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    kids = []
    sym = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Symbol >>")
    esc = lambda l: l.replace(chr(92), chr(92) * 2).replace("(", chr(92) + "(").replace(")", chr(92) + ")")
    for pg in pages:
        opts = pg if isinstance(pg, dict) else {"lines": pg}; lines = opts["lines"]
        body = ("0 0 0 rg 60 300 400 250 re f\n" if opts.get("rect") else "") + "BT 40 760 Td 11 TL\n"
        for l in lines:
            txt, size = (l if isinstance(l, tuple) else (l, 9))
            f = "/F2" if opts.get("symbol") and txt == lines[0] else "/F1"
            body += f"{f} {size} Tf ({esc(txt)}) '\n"
        body += "ET"
        c = add(f"<< /Length {len(body)} >>\nstream\n{body}\nendstream".encode())
        fonts = f"/F1 {font} 0 R" + (f" /F2 {sym} 0 R" if opts.get("symbol") else "")
        kids.append(add(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {c} 0 R /Resources << /Font << {fonts} >> >> >>".encode()))
    objs[1] = f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] /Count {len(kids)} >>".encode()
    out = b"%PDF-1.4\n"; offs = []
    for i, o in enumerate(objs, 1): offs.append(len(out)); out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    x = len(out); out += f"xref\n0 {len(objs)+1}\n0000000000 65535 f \n".encode() + "".join(f"{o:010d} 00000 n \n" for o in offs).encode()
    return out + f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF\n".encode()

def filler(tag, n=120): return [" ".join(f"{tag}{j}x{i}" for i in range(10)) for j in range(n // 10)]
PAGES = [filler("a", 250),
         ["Table 1: Widget returns by horizon", "Horizon     Return    Cost", "7d          1.5%      0.2", "30d         4.2%      0.9"] + filler("b", 60),
         ["Figure 1: Widget price over time"] + filler("c", 60),
         ["The model is x = y + z (1)", "alpha = beta * gamma (2)", "delta <= epsilon + 3 (3)", "rho = sigma / tau (4)"] + filler("d", 60)]

class E(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp()); self.env = {**os.environ, "RR_CACHE": str(self.d / "cache")}
        self.pdf = self.d / "paper.pdf"; self.pdf.write_bytes(make_pdf(PAGES))
    def rr(self, *a, stdin=None): return cli([*a], env=self.env, input=stdin)
    def extract(self, *flags):
        r = self.rr("extract", str(self.pdf), *flags); self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        return pathlib.Path(self.env["RR_CACHE"]) / [l for l in r.stdout.splitlines() if l.startswith("work dir:")][0].split("work dir:")[1].strip().replace(chr(92), "/").split("/")[-1], r.stdout
    def mark_all(self, h):
        for c in json.loads((h / "ledger.json").read_text())["chunks"]:
            t = (h / "chunks" / f"{c['id']}.txt").read_text().split()
            m = self.rr("mark", str(h), c["id"], "--quote", " ".join(t[-8:]), "--gist", "this chunk was read in the test " + c["id"]); self.assertEqual(m.returncode, 0, m.stderr)

    def test_inventory_finds_table_figure_and_equation_page(self):
        h, out = self.extract(); els = json.loads((h / "ledger.json").read_text())["elements"]
        self.assertEqual(sorted((e["kind"], e["label"], e["page"]) for e in els),
                         [("equation", "Eq p4", 4), ("figure", "Fig 1", 3), ("table", "Table 1", 2)])

    def test_table_page_becomes_a_layout_chunk_that_must_be_read(self):
        h, out = self.extract(); ids = [c["id"] for c in json.loads((h / "ledger.json").read_text())["chunks"]]
        self.assertIn("t001", ids); self.assertTrue((h / "chunks" / "t001.txt").read_text().startswith("[TABLE Table 1, page 2:"))
        self.assertIn("1.5%", (h / "chunks" / "t001.txt").read_text())
        self.assertNotEqual(self.rr("status", str(h)).returncode, 0)      # table chunk unread -> incomplete

    def test_tables_skip_names_them_not_read(self):
        h, out = self.extract("--tables", "skip"); self.assertNotIn("t001", [c["id"] for c in json.loads((h / "ledger.json").read_text())["chunks"]])
        self.assertIn("skipped by --tables skip", out)

    def test_verify_fails_until_notes_name_every_unread_element(self):
        h, _ = self.extract(); self.mark_all(h)
        n = self.d / "n.md"; n.write_text("Summary only (c001).\n")
        r = self.rr("verify", str(h), str(n)); self.assertNotEqual(r.returncode, 0); self.assertIn("Fig 1", r.stdout)
        n.write_text("Summary (c001).\n\nNot read: Fig 1, Eq p4\n")
        self.assertEqual(self.rr("verify", str(h), str(n)).returncode, 0, self.rr("verify", str(h), str(n)).stdout)

    def test_view_needs_the_code_printed_on_the_image_and_a_real_gist(self):
        h, _ = self.extract()
        spec = importlib.util.spec_from_file_location("rrmod", SCRIPT); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        m.secrets = types.SimpleNamespace(token_hex=lambda n: "ab12" if n == 2 else "5a17" * 4)
        d = m.load(str(h)); m.render_pages(str(h), d, str(self.pdf)); m.save(str(h), d)
        self.assertTrue((h / "figures" / "p03.png").exists())
        self.assertNotEqual(self.rr("view", str(h), "F01", "--code", "zzzz", "--gist", "a line chart rising from 1 to 4 over time").returncode, 0)
        self.assertNotEqual(self.rr("view", str(h), "F01", "--code", "ab12", "--gist", "too short").returncode, 0)
        ok = self.rr("view", str(h), "F01", "--code", "ab12", "--gist", "a line chart rising from 1 to 4 over the horizon"); self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn("viewed", self.rr("status", str(h)).stdout.lower())
        self.mark_all(h); n = self.d / "n.md"; n.write_text("Claim (c001).\nNot read: Eq p4\n")
        self.assertEqual(self.rr("verify", str(h), str(n)).returncode, 0)      # Fig 1 viewed, only Eq listed

    def test_non_pdf_has_no_elements(self):
        t = self.d / "x.txt"; t.write_text(" ".join(f"w{i}" for i in range(400)))
        r = self.rr("extract", str(t)); self.assertEqual(r.returncode, 0); self.assertNotIn("elements:", r.stdout)


    def _pdf(self, pages):
        self.pdf.write_bytes(make_pdf(pages))

    def test_figure_anchors_force_the_gist_to_quote_printed_labels(self):
        fig = ["Figure 1: Latency by backend"] + [("0.92", 6), ("Latency", 6), ("12.5%", 6), ("Backend", 6)] + [(l, 10) for l in filler("c", 60)]
        self._pdf([filler("a", 250), fig]); h, _ = self.extract()
        spec = importlib.util.spec_from_file_location("rrmod", SCRIPT); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        m.secrets = types.SimpleNamespace(token_hex=lambda n: "ab12" if n == 2 else "5a17" * 4)
        d = m.load(str(h)); self.assertGreaterEqual(len(d["elements"][0]["anchors"]), 3)
        m.render_pages(str(h), d, str(self.pdf)); m.save(str(h), d)
        bad = self.rr("view", str(h), "F01", "--code", "ab12", "--gist", "a bar chart that compares several backends by their speed")
        self.assertNotEqual(bad.returncode, 0); self.assertIn("at least 2 labels", bad.stderr)
        ok = self.rr("view", str(h), "F01", "--code", "ab12", "--gist", "Latency is 0.92 for the best backend and 12.5% for the worst one")
        self.assertEqual(ok.returncode, 0, ok.stderr); self.assertNotIn("code only", ok.stdout)

    def test_uncaptioned_drawing_is_found_by_ink_and_plain_text_is_not(self):
        self._pdf([filler("a", 250), {"lines": filler("b", 60), "rect": True}, filler("c", 60)]); h, out = self.extract()
        labs = [e["label"] for e in json.loads((h / "ledger.json").read_text())["elements"]]
        self.assertEqual(labs, ["Visual p2"])
        self._pdf([filler("a", 250), filler("b", 60), filler("c", 60)])
        h2, out2 = self.extract("--force"); self.assertEqual(json.loads((h2 / "ledger.json").read_text())["elements"], [])

    def test_math_font_page_with_two_math_lines_is_flagged_but_not_without_the_font(self):
        mathy = ["alpha = beta (1)", "delta <= epsilon (2)"] + filler("d", 60)
        self._pdf([filler("a", 250), {"lines": mathy, "symbol": True}]); h, _ = self.extract()
        self.assertEqual([e["label"] for e in json.loads((h / "ledger.json").read_text())["elements"]], ["Eq p2"])
        self._pdf([filler("a", 250), {"lines": mathy}]); h2, _ = self.extract("--force")
        self.assertEqual(json.loads((h2 / "ledger.json").read_text())["elements"], [])

    def test_limits_report_names_what_needs_an_extra_tool(self):
        h, _ = self.extract(); out = self.rr("limits", str(h)).stdout
        self.assertIn("## Limits of this read", out); self.assertIn("image-viewing tool", out); self.assertIn("Fig 1", out)
        self.assertNotIn("Table 1", out)                                   # its chunk is only unread text, not a missing tool
        h2, _ = self.extract("--force", "--tables", "skip"); self.assertIn("Table 1", self.rr("limits", str(h2)).stdout)

    def test_table_page_can_also_be_viewed_as_a_cross_check(self):
        h, _ = self.extract("--visual"); self.mark_all(h)
        spec = importlib.util.spec_from_file_location("rrmod", SCRIPT); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        self.assertTrue((h / "figures" / "p02.png").exists())          # table page rendered too


    def test_extract_works_without_pillow_and_says_what_was_skipped(self):
        stub = self.d / "stub"; stub.mkdir(); (stub / "PIL.py").write_text("raise ImportError('blocked for test')\n")
        env = {**self.env, "PYTHONPATH": str(stub) + os.pathsep + str(ROOT)}
        run = lambda *a: subprocess.run([sys.executable, "-m", "readthisplz", *a], capture_output=True, text=True, encoding="utf-8", env=env)      # a real process: Pillow is blocked at import
        r = run("extract", str(self.pdf))
        self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("Pillow not installed", r.stdout); self.assertIn("table", r.stdout)
        v = run("extract", str(self.pdf), "--visual", "--force")
        self.assertNotEqual(v.returncode, 0); self.assertIn("pip install pillow", v.stderr)


    def test_figure_text_is_extracted_as_a_chunk_and_counts_as_partly_read(self):
        labels = [(w, 6) for w in ("Latency", "Backend", "0.92", "0.40", "12.5%", "Lexical", "KeyPath", "0.78")]
        self._pdf([filler("a", 250), labels + [("Figure 1: Latency by backend", 9)] + [(l, 10) for l in filler("c", 60)]]); h, out = self.extract()
        led = json.loads((h / "ledger.json").read_text()); el = led["elements"][0]; self.assertEqual((el["kind"], el["chunk"]), ("figure", "f001"))
        txt = (h / "chunks" / "f001.txt").read_text(encoding="utf-8"); self.assertIn("[FIGURE TEXT Fig 1, page 2", txt)
        for w in ("0.92", "12.5%", "Latency", "KeyPath"): self.assertIn(w, txt)
        self.assertIn("1 figure texts", out); self.assertIn("figures 1 (NOT READ 1)", self.rr("status", str(h)).stdout)                  # unread until the agent marks the chunk
        self.assertIn("\n", txt); self.assertNotIn("\\n", txt)                                                                           # real newlines, never a literal backslash-n
        self.mark_all(h); st = self.rr("status", str(h)).stdout; self.assertIn("figures 1 (NOT READ 0)", st)
        lim = self.rr("limits", str(h)).stdout; self.assertIn("Partly read: 1 figure(s)", lim); self.assertIn("Fig 1", lim); self.assertIn("Shapes, trends", lim)
        n = self.d / "n.md"; n.write_text("Summary only (c001).\n"); self.assertEqual(self.rr("verify", str(h), str(n)).returncode, 0, self.rr("verify", str(h), str(n)).stdout)   # nothing unread to name

    def test_figure_text_can_be_switched_off_and_the_figure_is_then_not_read(self):
        labels = [(w, 6) for w in ("Latency", "Backend", "0.92", "0.40", "12.5%", "Lexical")]
        self._pdf([filler("a", 250), labels + [("Figure 1: Latency by backend", 9)] + [(l, 10) for l in filler("c", 60)]]); h, out = self.extract("--figure-text", "off")
        self.assertNotIn("f001", [c["id"] for c in json.loads((h / "ledger.json").read_text())["chunks"]]); self.assertIn("NOT READ", out)

    def test_a_figure_with_no_printed_text_stays_not_read(self):
        self._pdf([filler("a", 250), {"lines": ["Figure 1: a photo"] + filler("b", 60), "rect": True}]); h, out = self.extract()
        led = json.loads((h / "ledger.json").read_text()); fig = [e for e in led["elements"] if e["kind"] == "figure"][0]; self.assertNotIn("chunk", fig)
        self.mark_all(h); self.assertIn("NOT READ", self.rr("status", str(h)).stdout)

    def test_equation_text_chunk_has_the_math_lines_and_their_neighbours_and_is_marked_unverified(self):
        eq = ["Before the equations we state the setting.", "The model is x = y + z (1)", "alpha = beta * gamma (2)", "delta <= epsilon + 3 (3)", "rho = sigma / tau (4)", "After the equations we continue."] + filler("d", 60)
        self._pdf([filler("a", 250), eq]); h, out = self.extract(); led = json.loads((h / "ledger.json").read_text())
        el = [e for e in led["elements"] if e["kind"] == "equation"][0]; self.assertEqual(el["chunk"], "q001"); txt = (h / "chunks" / "q001.txt").read_text(encoding="utf-8")
        for expect in ("[EQUATION TEXT page 2", "x = y + z (1)", "rho = sigma / tau (4)", "Before the equations", "After the equations", "Check against a page image"): self.assertIn(expect, txt)
        self.assertIn("equations 1 (NOT READ 1)", self.rr("status", str(h)).stdout); self.mark_all(h); self.assertIn("equations 1 (NOT READ 0)", self.rr("status", str(h)).stdout); self.assertIn("equation page(s) were read as TEXT only", self.rr("limits", str(h)).stdout)

    def test_equation_text_off_leaves_the_page_not_read(self):
        eq = ["x = y + z (1)", "alpha = beta (2)", "delta <= eps (3)"] + filler("d", 60); self._pdf([filler("a", 250), eq]); h, out = self.extract("--equation-text", "off")
        self.assertNotIn("q001", [c["id"] for c in json.loads((h / "ledger.json").read_text())["chunks"]]); self.assertIn("equations 1 (NOT READ 1)", out)

    def test_side_by_side_figures_get_the_text_of_their_own_column(self):
        m = load_core_module(); pdf = self.d / "x.pdf"; pdf.write_bytes(b"%PDF"); key = str(pdf.resolve())
        def line(x0, y0, x1, y1, text, n=1): return (x0, y0, x1, y1, text, n)
        small = [line(60, 100 + 12 * i, 120, 108 + 12 * i, f"left{i} 1.{i}") for i in range(7)] + [line(330, 100 + 12 * i, 390, 108 + 12 * i, f"right{i} 9.{i}") for i in range(7)]
        caps = [line(54, 231, 290, 240, "Figure 2: left chart", 4), line(318, 231, 560, 240, "Figure 3: right chart", 4)]
        m.INV_LD[key] = [{"w": 612.0, "h": 792.0, "words": [], "anchors": [], "med": 10.0, "lines": small + caps}]
        m.crop_text = lambda path, pg, box: " ".join(f"col@{int(box[0])}" for _ in range(5))
        els = [{"id": "F01", "kind": "figure", "label": "Fig 2", "page": 1}, {"id": "F02", "kind": "figure", "label": "Fig 3", "page": 1}]
        chunks = m.figure_text_chunks(pdf, els)
        self.assertEqual((els[0]["chunk"], els[1]["chunk"]), ("f001", "f002")); self.assertIn("col@56", chunks[0]); self.assertIn("col@32", chunks[1])    # left figure = left crop, right figure = right crop

if __name__ == "__main__": unittest.main()
