try: from tests.helpers import cli
except ImportError: from helpers import cli
import http.server, json, os, pathlib, subprocess, sys, tempfile, threading, unittest, zipfile
ROOT = pathlib.Path(__file__).resolve().parents[1]
os.environ["PYTHONPATH"] = str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")
CMD = [sys.executable, "-m", "readthisplz"]
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
CORE = ('<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:dcterms="http://purl.org/dc/terms/"><dc:title>The Widget Handbook Volume One</dc:title><dcterms:modified>2026-03-04T10:00:00Z</dcterms:modified></cp:coreProperties>')
def words(tag, n=250): return " ".join(f"{tag}{i}" for i in range(n))

def make_docx(path, images=1):
    body = f'<w:p><w:r><w:t>{words("dx")}</w:t></w:r></w:p><w:p><w:r><w:t>Tab</w:t></w:r><w:r><w:tab/></w:r><w:r><w:t>here</w:t></w:r></w:p>' \
           '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Alpha</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Beta</w:t></w:r></w:p></w:tc></w:tr>' \
           '<w:tr><w:tc><w:p><w:r><w:t>1.5%</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>2.5%</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>')
        z.writestr("docProps/core.xml", CORE)
        for i in range(images): z.writestr(f"word/media/image{i+1}.png", b"\x89PNG fake")

def make_pptx(path):
    A = "http://schemas.openxmlformats.org/drawingml/2006/main"; P = "http://schemas.openxmlformats.org/presentationml/2006/main"
    sl = lambda t: f'<p:sld xmlns:a="{A}" xmlns:p="{P}"><p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{t}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("ppt/slides/slide2.xml", sl("Second slide text " + words("sb", 120)))
        z.writestr("ppt/slides/slide1.xml", sl("First slide text " + words("sa", 120)))
        z.writestr("ppt/notesSlides/notesSlide1.xml", sl("Speaker note for slide one"))
        z.writestr("docProps/core.xml", CORE)

def make_odt(path):
    ns = 'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("content.xml", f'<office:document-content {ns}><office:body><office:text><text:h>Heading One</text:h><text:p>{words("od")} a<text:s/>b</text:p></office:text></office:body></office:document-content>')

def make_epub(path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("META-INF/container.xml", '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>')
        z.writestr("OEBPS/content.opf", '<package xmlns="http://www.idpf.org/2007/opf"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>The Epub Book Of Widgets</dc:title></metadata>'
                   '<manifest><item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/><item id="c2" href="ch2.xhtml" media-type="application/xhtml+xml"/><item id="im" href="i.png" media-type="image/png"/></manifest>'
                   '<spine><itemref idref="c2"/><itemref idref="c1"/></spine></package>')
        z.writestr("OEBPS/ch1.xhtml", f"<html><body><p>CHAPTER-ONE {words('e1', 150)}</p></body></html>")
        z.writestr("OEBPS/ch2.xhtml", f"<html><body><p>CHAPTER-TWO {words('e2', 150)}</p></body></html>")

RTF = "{\\rtf1\\ansi\\deff0 {\\fonttbl{\\f0 Arial;}}\\f0 Caf\\'e9 and the author\\u8217?s model\\par " + words("rt") + "\\par}"

class Serve:
    def __init__(self, routes):
        outer = routes
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(s):
                r = outer.get(s.path)
                if not r: s.send_response(404); s.end_headers(); return
                s.send_response(200); s.send_header("Content-Type", r[0]); s.end_headers(); s.wfile.write(r[1])
            def log_message(s, *a): pass
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
    def url(self, p): return f"http://127.0.0.1:{self.port}{p}"
    def stop(self): self.srv.shutdown(); self.srv.server_close()

class F(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp()); self.env = {**os.environ, "RR_CACHE": str(self.d / "cache")}
    def rr(self, *a): return cli([*a], env=self.env)
    def work(self, out): return pathlib.Path(self.env["RR_CACHE"]) / [l for l in out.splitlines() if l.startswith("work dir:")][0].split("work dir:")[1].strip().replace(chr(92), "/").split("/")[-1]
    def chunk(self, h, i=1): return (h / "chunks" / f"c{i:03d}.txt").read_text(encoding="utf-8")

    def test_docx_text_table_title_date_and_images(self):
        f = self.d / "report.docx"; make_docx(f)
        out = self.rr("check", str(f)).stdout
        self.assertIn("The Widget Handbook Volume One", out); self.assertIn("2026-03-04T10:00:00Z (modified) [metadata]", out)
        r = self.rr("extract", str(f)); self.assertEqual(r.returncode, 0, r.stderr); h = self.work(r.stdout)
        t = self.chunk(h); self.assertIn("dx5", t); self.assertIn("Tab here", t); self.assertIn("[TABLE]\nAlpha | Beta\n1.5% | 2.5%\n[/TABLE]", t)
        self.assertIn("Images x1", r.stdout); self.assertIn("NOT READ", r.stdout)

    def test_docx_images_must_be_named_in_notes_and_cannot_be_viewed(self):
        f = self.d / "r.docx"; make_docx(f, images=2); h = self.work(self.rr("extract", str(f)).stdout)
        for c in json.loads((h / "ledger.json").read_text())["chunks"]:
            t = (h / "chunks" / f"{c['id']}.txt").read_text(encoding="utf-8").split()
            self.assertEqual(self.rr("mark", str(h), c["id"], "--quote", " ".join(t[-7:]), "--gist", "marking this chunk as read now").returncode, 0)
        n = self.d / "n.md"; n.write_text("Summary only.\n"); bad = self.rr("verify", str(h), str(n))
        self.assertNotEqual(bad.returncode, 0); self.assertIn("Images x2", bad.stdout)
        self.assertNotEqual(self.rr("view", str(h), "F01", "--code", "abcd", "--gist", "a diagram of the widget with many labelled parts").returncode, 0)
        n.write_text("Claim (c001).\nNot read: Images x2\n"); self.assertEqual(self.rr("verify", str(h), str(n)).returncode, 0)

    def test_pptx_slides_in_numeric_order_with_notes(self):
        f = self.d / "deck.pptx"; make_pptx(f); h = self.work(self.rr("extract", str(f)).stdout); t = self.chunk(h)
        self.assertLess(t.index("First slide text"), t.index("Second slide text")); self.assertIn("Speaker note for slide one", t)

    def test_odt_and_epub_spine_order_and_rtf_decoding(self):
        o = self.d / "a.odt"; make_odt(o); self.assertIn("Heading One", self.chunk(self.work(self.rr("extract", str(o)).stdout))); self.assertIn("a b", self.chunk(self.work(self.rr("extract", str(o), "--force").stdout)))
        e = self.d / "b.epub"; make_epub(e); r = self.rr("extract", str(e)); t = self.chunk(self.work(r.stdout))
        self.assertLess(t.index("CHAPTER-TWO"), t.index("CHAPTER-ONE"))            # spine order, not file order
        self.assertIn("Images x1", r.stdout); self.assertIn("The Epub Book Of Widgets", self.rr("check", str(e)).stdout)
        g = self.d / "c.rtf"; g.write_text(RTF, encoding="utf-8"); t = self.chunk(self.work(self.rr("extract", str(g)).stdout))
        self.assertIn("Café", t); self.assertIn("author’s", t); self.assertNotIn("\\par", t); self.assertNotIn("fonttbl", t)

    def test_bad_zip_and_entity_bomb_are_refused_politely(self):
        bad = self.d / "x.docx"; bad.write_bytes(b"not a zip"); r = self.rr("extract", str(bad))
        self.assertNotEqual(r.returncode, 0); self.assertIn("not a valid docx", r.stderr); self.assertNotIn("Traceback", r.stderr)
        bomb = self.d / "b.docx"
        with zipfile.ZipFile(bomb, "w") as z: z.writestr("word/document.xml", f'<!DOCTYPE d [<!ENTITY a "aaaa">]><w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>&a;</w:t></w:r></w:p></w:body></w:document>')
        r = self.rr("extract", str(bomb)); self.assertNotEqual(r.returncode, 0); self.assertIn("entities", r.stderr); self.assertNotIn("Traceback", r.stderr)

    def test_scan_finds_documents_alongside_pdfs_and_text(self):
        make_docx(self.d / "a.docx"); make_epub(self.d / "b.epub"); (self.d / "c.txt").write_text(words("tx", 300))
        out = self.rr("scan", str(self.d)).stdout; self.assertIn("3 files, 3 papers", out)

    def test_url_check_extract_and_change_detection(self):
        page = lambda tag: f"<html><head><title>Live Study of Widgets</title></head><body><p>Published Jun 2, 2026</p><p>{words(tag, 300)}</p></body></html>".encode()
        routes = {"/post_v2.html": ("text/html; charset=utf-8", page("aa")), "/doc": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", b""),
                  "/pic": ("image/png", b"\x89PNG"), "/bin": ("application/octet-stream", b"zz")}
        make_docx(self.d / "s.docx"); routes["/doc"] = (routes["/doc"][0], (self.d / "s.docx").read_bytes())
        s = Serve(routes)
        try:
            u = s.url("/post_v2.html"); out = self.rr("check", u).stdout
            self.assertIn("NEW", out); self.assertIn("Jun 2, 2026 (published)", out); self.assertIn("[url]", out); self.assertIn("v2 [url]", out)
            r = self.rr("extract", u); self.assertEqual(r.returncode, 0, r.stderr); h = self.work(r.stdout); self.assertIn("aa7", self.chunk(h))
            self.assertEqual(json.loads((h / "meta.json").read_text())["url"], u)
            self.assertIn("CACHED-PARTIAL", self.rr("check", u).stdout)                 # same bytes -> same cache entry
            routes["/post_v2.html"] = ("text/html", page("bb")); out = self.rr("check", u).stdout   # the page changed
            self.assertIn("NEW", out); self.assertIn("SAME-TITLE, DIFFERENT BYTES", out)
            d = self.rr("extract", s.url("/doc")); self.assertEqual(d.returncode, 0, d.stderr); self.assertIn("dx3", self.chunk(self.work(d.stdout)))
            self.assertIn("not a readable document", self.rr("check", s.url("/pic")).stderr)
            self.assertIn("not a readable document", self.rr("check", s.url("/bin")).stderr)
            self.assertIn("HTTP 404", self.rr("check", s.url("/missing")).stderr)
        finally: s.stop()

    def test_only_http_and_https_are_fetched(self):
        for bad in ("file:///etc/passwd", "ftp://example.com/x.pdf"):
            r = self.rr("check", bad); self.assertNotEqual(r.returncode, 0); self.assertIn("only http and https", r.stderr)

    def test_javascript_shell_page_gets_a_helpful_refusal(self):
        s = Serve({"/app": ("text/html", b"<html><head><title>My App</title></head><body><div id=root></div><script>render()</script></body></html>")})
        try: r = self.rr("extract", s.url("/app")); self.assertNotEqual(r.returncode, 0); self.assertIn("JavaScript", r.stderr)
        finally: s.stop()


    def test_arxiv_requests_are_spaced_15_seconds_apart_across_runs(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("m", ROOT / "readthisplz" / "core.py"); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        clock = [1000.0]; slept = []
        now = lambda: clock[0]; sleep = lambda s: (slept.append(s), clock.__setitem__(0, clock[0] + s))
        st = self.d / "state"
        self.assertEqual(m.polite_wait("arxiv.org", st, now, sleep), 0.0)                 # first request: no wait
        clock[0] += 4; self.assertAlmostEqual(m.polite_wait("export.arxiv.org", st, now, sleep), 11.0)   # 4 s later: wait the other 11 s (subdomain too)
        clock[0] += 20; self.assertEqual(m.polite_wait("arxiv.org", st, now, sleep), 0.0)  # 20 s later: no wait
        self.assertEqual(m.polite_wait("example.com", st, now, sleep), 0.0)               # other hosts are not delayed
        self.assertEqual(slept, [11.0])

if __name__ == "__main__": unittest.main()
