try: from tests.helpers import cli
except ImportError: from helpers import cli
import json, os, pathlib, subprocess, sys, tempfile, unittest, zipfile
ROOT = pathlib.Path(__file__).resolve().parents[1]
os.environ["PYTHONPATH"] = str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")
CMD = [sys.executable, "-m", "readthisplz"]
NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
RN = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

def make_xlsx(path, rows=40, hidden=True, chart=True):
    strings = ["Name", "Score", "Note", "Alpha café"] + [f"label{i}" for i in range(rows)]
    def row(i):  # sparse: column B is missing on every 5th row
        cells = f'<c r="A{i}" t="s"><v>{4 + (i - 2) % rows}</v></c>'
        if i % 5: cells += f'<c r="B{i}"><v>{i * 1.5}</v></c>'
        cells += f'<c r="D{i}" t="b"><v>{i % 2}</v></c><c r="E{i}" t="inlineStr"><is><t>inline{i}</t></is></c>'
        return f'<row r="{i}">{cells}</row>'
    head = '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row>'
    data = head + "".join(row(i) for i in range(2, rows + 2))
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{NS}" xmlns:r="{RN}"><sheets><sheet name="Data" sheetId="1" r:id="rId1"/><sheet name="Secret" sheetId="2" state="hidden" r:id="rId2"/></sheets></workbook>' if hidden
                   else f'<workbook xmlns="{NS}" xmlns:r="{RN}"><sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Target="/xl/worksheets/sheet2.xml"/></Relationships>')
        z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{NS}">' + "".join(f"<si><t>{s}</t></si>" for s in strings) + "</sst>")
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{NS}"><sheetData>{data}</sheetData></worksheet>')
        z.writestr("xl/worksheets/sheet2.xml", f'<worksheet xmlns="{NS}"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>hidden-sheet-content words here to make it count</t></is></c></row></sheetData></worksheet>')
        z.writestr("docProps/core.xml", '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Quarterly Widget Scores</dc:title></cp:coreProperties>')
        if chart: z.writestr("xl/charts/chart1.xml", "<c/>")

class D(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp()); self.env = {**os.environ, "RR_CACHE": str(self.d / "cache")}
    def rr(self, *a, env=None): return cli([*a], env=env or self.env)
    def read(self, f, **kw):
        r = self.rr("extract", str(f), **kw); self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        h = pathlib.Path(self.env["RR_CACHE"]) / [l for l in r.stdout.splitlines() if l.startswith("work dir:")][0].split("work dir:")[1].strip().replace(chr(92), "/").split("/")[-1]
        return r.stdout, "\n".join((h / "chunks" / f"{c['id']}.txt").read_text(encoding="utf-8") for c in json.loads((h / "ledger.json").read_text())["chunks"])

    def test_csv_header_row_count_quotes_and_unicode(self):
        f = self.d / "scores.csv"
        rows = ['name,score,"note, with comma"'] + [f'café{i},{i * 2.5},"x, y {i}"' for i in range(60)]
        f.write_text("\n".join(rows), encoding="utf-8"); out, t = self.read(f)
        self.assertIn("[DATASET scores: 61 rows x 3 columns", t); self.assertIn("columns: name | score | note, with comma", t); self.assertIn("café7 | 17.5 | x, y 7", t)

    def test_tsv_semicolon_and_cp1252_bytes(self):
        a = self.d / "a.tsv"; a.write_text("\n".join(["k\tv"] + [f"key{i}\t{i}" for i in range(40)]), encoding="utf-8"); self.assertIn("key9 | 9", self.read(a)[1])
        b = self.d / "b.csv"; b.write_bytes(("\n".join(["k;v"] + [f"café{i};{i}" for i in range(40)])).encode("cp1252")); t = self.read(b)[1]
        self.assertIn("café5 | 5", t); self.assertIn("delimiter ';'", t)

    def test_too_many_rows_is_refused_not_truncated(self):
        f = self.d / "big.csv"; f.write_text("\n".join(["a,b"] + [f"{i},{i}" for i in range(100)]), encoding="utf-8")
        r = self.rr("extract", str(f), env={**self.env, "RR_MAX_ROWS": "50"}); self.assertNotEqual(r.returncode, 0)
        self.assertIn("more than 50 rows", r.stderr); self.assertIn("fake coverage", r.stderr); self.assertNotIn("Traceback", r.stderr)

    def test_xlsx_sheets_sparse_cells_booleans_hidden_and_charts(self):
        f = self.d / "book.xlsx"; make_xlsx(f); out, t = self.read(f)
        self.assertIn("[DATASET Data: 41 rows x 5 columns]", t); self.assertIn("columns: Name | Score | Note |  | ", t)
        self.assertIn("| TRUE |", t); self.assertIn("| FALSE |", t)                        # booleans
        self.assertIn("label0 | 3.0 |  | FALSE | inline2", t)                              # shared string, number, EMPTY C, boolean, inline string
        self.assertIn("[DATASET Secret: 1 rows x 1 columns, HIDDEN sheet]", t); self.assertIn("hidden-sheet-content", t)
        self.assertIn("Charts/images x1", out); self.assertIn("NOT READ", out)
        self.assertIn("Quarterly Widget Scores", self.rr("check", str(f)).stdout)

    def test_xlsx_row_cap_and_bad_zip(self):
        f = self.d / "big.xlsx"; make_xlsx(f, rows=80)
        r = self.rr("extract", str(f), env={**self.env, "RR_MAX_ROWS": "50"}); self.assertNotEqual(r.returncode, 0); self.assertIn("more than 50 rows", r.stderr)
        bad = self.d / "bad.xlsx"; bad.write_bytes(b"nope"); r = self.rr("extract", str(bad)); self.assertIn("not a valid xlsx", r.stderr); self.assertNotIn("Traceback", r.stderr)

    def test_numbers_in_a_dataset_can_be_cited_and_verified(self):
        f = self.d / "n.csv"; f.write_text("\n".join(["name,score"] + [f"item{i},{i}.5" for i in range(50)]), encoding="utf-8"); out, _ = self.read(f)
        h = pathlib.Path(self.env["RR_CACHE"]) / [l for l in out.splitlines() if l.startswith("work dir:")][0].split("work dir:")[1].strip().replace(chr(92), "/").split("/")[-1]
        for c in json.loads((h / "ledger.json").read_text())["chunks"]:
            tt = (h / "chunks" / f"{c['id']}.txt").read_text(encoding="utf-8").split()
            self.assertEqual(self.rr("mark", str(h), c["id"], "--quote", " ".join(tt[-6:]), "--gist", "marks this data chunk as read now").returncode, 0)
        n = self.d / "n.md"; n.write_text("The file has 51 rows (c001) and item7 scores 7.5 (c001).\n")
        self.assertEqual(self.rr("verify", str(h), str(n)).returncode, 0)
        n.write_text("The file has 51 rows and item7 scores 99.5.\n"); bad = self.rr("verify", str(h), str(n)); self.assertNotEqual(bad.returncode, 0); self.assertIn("99.5", bad.stdout)

    def test_word_floor_is_40_for_non_pdf_and_still_200_for_pdf(self):
        ok = self.d / "short.txt"; ok.write_text(" ".join(f"w{i}" for i in range(50))); self.assertEqual(self.rr("extract", str(ok)).returncode, 0)
        no = self.d / "tiny.txt"; no.write_text(" ".join(f"w{i}" for i in range(20))); r = self.rr("extract", str(no)); self.assertNotEqual(r.returncode, 0); self.assertIn("under 40 words", r.stderr)
        from tests.test_elements import make_pdf
        pdf = self.d / "s.pdf"; pdf.write_bytes(make_pdf([[" ".join(f"w{i}" for i in range(60))]])); r = self.rr("extract", str(pdf)); self.assertNotEqual(r.returncode, 0); self.assertIn("under 200 words", r.stderr)

    def test_scan_finds_data_files(self):
        (self.d / "a.csv").write_text("\n".join(["a,b"] + [f"{i},{i}" for i in range(40)]), encoding="utf-8"); make_xlsx(self.d / "b.xlsx")
        self.assertIn("2 files, 2 papers", self.rr("scan", str(self.d)).stdout)

if __name__ == "__main__": unittest.main()
