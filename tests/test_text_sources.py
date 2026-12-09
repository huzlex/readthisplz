try: from tests.helpers import cli
except ImportError: from helpers import cli
import json, mailbox, os, pathlib, subprocess, sys, tempfile, unittest
from email.message import EmailMessage
ROOT = pathlib.Path(__file__).resolve().parents[1]
os.environ["PYTHONPATH"] = str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")
CMD = [sys.executable, "-m", "readthisplz"]
def words(tag, n=80): return " ".join(f"{tag}{i}" for i in range(n))

def make_msg(subject, body, attach=False):
    m = EmailMessage(); m["From"] = "alice@example.com"; m["To"] = "bob@example.com"; m["Date"] = "Mon, 2 Mar 2026 10:00:00 +0000"; m["Subject"] = subject
    m.set_content(body)
    if attach: m.add_attachment(b"%PDF fake", maintype="application", subtype="pdf", filename="invoice.pdf")
    return m

class T(unittest.TestCase):
    def setUp(self):
        self.d = pathlib.Path(tempfile.mkdtemp()); self.env = {**os.environ, "RR_CACHE": str(self.d / "cache")}
    def rr(self, *a, env=None): return cli([*a], env=env or self.env)
    def read(self, f):
        r = self.rr("extract", str(f)); self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        h = pathlib.Path(self.env["RR_CACHE"]) / [l for l in r.stdout.splitlines() if l.startswith("work dir:")][0].split("work dir:")[1].strip().replace(chr(92), "/").split("/")[-1]
        return r.stdout, "\n".join((h / "chunks" / f"{c['id']}.txt").read_text(encoding="utf-8") for c in json.loads((h / "ledger.json").read_text())["chunks"])

    def test_eml_headers_body_and_attachments_listed(self):
        f = self.d / "a.eml"; f.write_bytes(bytes(make_msg("Quarterly numbers", words("body"), attach=True)))
        out, t = self.read(f); self.assertIn("Subject: Quarterly numbers", t); self.assertIn("From: alice@example.com", t); self.assertIn("body5", t)
        self.assertIn("[ATTACHMENTS NOT READ: invoice.pdf]", t); self.assertIn("Attachments x1", out)

    def test_mbox_every_message_in_order(self):
        f = self.d / "m.mbox"; box = mailbox.mbox(str(f))
        for i in range(3): box.add(make_msg(f"Subject number {i}", words(f"m{i}x", 30)))
        box.flush(); box.close(); out, t = self.read(f)
        self.assertLess(t.index("=== message 1 ==="), t.index("=== message 3 ===")); self.assertIn("Subject: Subject number 2", t); self.assertIn("m2x7", t)

    def test_telegram_style_chat_export(self):
        f = self.d / "chat.json"
        f.write_text(json.dumps({"name": "Team", "messages": [{"date": f"2026-03-0{1 + i % 9}", "from": "Ann" if i % 2 else "Bob", "text": [f"hello {i} ", {"type": "bold", "text": "world"}]} for i in range(40)]}), encoding="utf-8")
        out, t = self.read(f); self.assertIn("[CHAT EXPORT: Team | 40 messages]", t); self.assertIn("Ann: hello 1 world", t)

    def test_openapi_json_gets_an_endpoint_index_first(self):
        spec = {"openapi": "3.0.0", "info": {"title": "Widget API", "version": "2.1"}, "paths": {f"/widgets/{i}": {"get": {"summary": f"get widget {i}", "tags": ["widgets"]}, "delete": {"operationId": f"del{i}"}} for i in range(12)},
                "components": {"schemas": {"Widget": {"type": "object", "description": words("d", 40)}}}}
        f = self.d / "api.json"; f.write_text(json.dumps(spec), encoding="utf-8"); out, t = self.read(f)
        self.assertTrue(t.startswith("[API INDEX: Widget API 2.1 | 24 operations, 1 schemas]")); self.assertIn("GET    /widgets/3  | get widget 3  | tags: widgets", t); self.assertIn("DELETE /widgets/3", t)

    def test_openapi_yaml_sql_and_proto_get_indexes(self):
        y = self.d / "api.yaml"; y.write_text("openapi: 3.0.0\ninfo:\n  title: X\npaths:\n  /a:\n    get:\n      summary: s\n    post:\n      summary: p\n  /b/{id}:\n    delete:\n      summary: d\n" + words("pad", 60)); self.assertIn("[API INDEX (yaml): 3 operations]", self.read(y)[1])
        q = self.d / "schema.sql"; q.write_text("CREATE TABLE users (id int);\nCREATE TABLE IF NOT EXISTS orders (id int);\nCREATE INDEX idx_o ON orders(id);\n-- " + words("pad", 60)); self.assertIn("[SCHEMA INDEX: 3 objects] table users; table orders; index idx_o", self.read(q)[1])
        p = self.d / "s.proto"; p.write_text("service Svc {\n  rpc Get (Req) returns (Res);\n}\nmessage Req {}\nmessage Res {}\n// " + words("pad", 60)); self.assertIn("[PROTO INDEX: 4 definitions]", self.read(p)[1])

    def test_logs_and_unknown_text_extensions_are_read_but_a_giant_one_is_refused(self):
        f = self.d / "app.log"; f.write_text("\n".join(f"2026-03-01 INFO line {i} " + words("l", 3) for i in range(40)), encoding="utf-8"); self.assertIn("line 7", self.read(f)[1])
        g = self.d / "big.log"; g.write_text("\n".join(f"line {i} " + words("z", 5) for i in range(60)), encoding="utf-8")
        r = self.rr("extract", str(g), env={**self.env, "RR_MAX_WORDS": "50"}); self.assertNotEqual(r.returncode, 0); self.assertIn("limit 50", r.stderr)

    def test_images_audio_video_archives_and_binaries_are_refused_with_advice(self):
        cases = {"x.png": "is an image", "x.mp3": "audio or video", "x.mp4": "transcript", "x.zip": "archive", "blob.dat": "binary"}
        for name, expect in cases.items():
            f = self.d / name; f.write_bytes(b"\x00\x01\x02 data" * 50); r = self.rr("extract", str(f))
            self.assertNotEqual(r.returncode, 0, name); self.assertIn(expect, r.stderr, name); self.assertNotIn("Traceback", r.stderr, name)

    def test_code_files_are_readable_directly(self):
        f = self.d / "mod.py"; f.write_text("def f():\n    return 1\n" + "# " + words("c", 80), encoding="utf-8"); self.assertIn("def f():\n    return 1", self.read(f)[1])

if __name__ == "__main__": unittest.main()
