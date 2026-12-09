#!/usr/bin/env python3
"""readthisplz: make 'I read it' a checkable fact. Standard library + Pillow (Pillow optional).

  rtplz check <file>                       NEW / CACHED / other versions (by hash + title)
  rtplz scan <folder>                      find papers, group versions, show what is new
  rtplz extract <file> [outdir]            chunks + ledger (default: cache by hash)
  rtplz recall <words...>                  search read chunks of all cached papers
  rtplz list                               cached papers
  rtplz mark <outdir> <cid> --quote Q --gist G   record proof of reading one chunk
  rtplz next <outdir> [-n 3]               print the next unread chunk(s)
  rtplz mark-batch <outdir> <json|->       mark several chunks, same checks each
  rtplz render <outdir> / view <outdir> <id> --code C --gist G   figures and equations: see the page image
  rtplz status <outdir>                    coverage report
  rtplz verify <outdir> [note.md ...]      exit 1 unless coverage 100% and every cited quote is verbatim
  rtplz vault <outdir> <vaultdir> [--keywords a,b,c]   build the Obsidian vault
"""
import argparse, collections, hashlib, io, json, os, pathlib, platform, re, secrets, shutil, subprocess, sys, unicodedata, urllib.error, urllib.parse, urllib.request

__version__ = "0.12.0"
for _s in (sys.stdout, sys.stderr):                       # Windows consoles default to cp1252 and crash on unicode
    try: _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError): pass

TOOLS_USED: dict = {}
TRUSTED_DIRS = ("/usr/", "/bin/", "/sbin/", "/opt/homebrew/", "/opt/local/", "/snap/", "/nix/store/")

def untrusted_tools(tools: dict) -> list:
    """Tools that gave us the text but sit outside the system folders (a fake pdftotext first on PATH could feed any text). RR_TRUSTED_TOOLS adds folders. Not checked on Windows."""
    if os.name == "nt": return []
    extra = tuple(os.path.realpath(x).rstrip("/") + "/" for x in os.environ.get("RR_TRUSTED_TOOLS", "").split(os.pathsep) if x)       # realpath: macOS /var is /private/var
    return [f"{n} = {p}" for n, p in tools.items() if not str(p).startswith(TRUSTED_DIRS + extra)]

def run(cmd, **kw):
    """subprocess with UTF-8 text and a friendly error when a poppler tool is missing."""
    w = shutil.which(cmd[0])
    if w: TOOLS_USED[str(cmd[0])] = os.path.realpath(w)
    try: return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    except FileNotFoundError:
        sys.exit(f"REFUSE: '{cmd[0]}' not found. Install poppler, then run: rtplz doctor")

def rtext(p): return pathlib.Path(p).read_text(encoding="utf-8", errors="replace")
def wtext(p, t): pathlib.Path(p).write_text(t, encoding="utf-8", newline="\n")

def safe_name(s: str) -> str:
    """A file name that is legal on Windows, macOS and Linux (no : ? * " < > | / \\)."""
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", s).strip(" .") or "untitled"

CHUNK_WORDS = 900
MIN_QUOTE_WORDS = 6
STOP = set("""a an and are as at be been but by can could did do does for from had has have he her his how i if in into is it its
may might more most no not of on or our she should so some such than that the their them then there these they this those to
under up us was we were what when where which while who will with would you your also both each other only over same
between within without using use used et al fig figure table eq equation""".split())

_FOLD = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-", "\u2212": "-", "\ufb01": "fi", "\ufb02": "fl", "\u00a0": " "})

HAN = "\u2e80-\u2e99\u2e9b-\u2ef3\u2f00-\u2fd5\u3005-\u3007\u3021-\u3029\u3038-\u303c\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufa6d\ufa70-\ufad9\U00020000-\U0002a6df\U0002a700-\U0002b739\U0002b740-\U0002b81d\U0002b820-\U0002cea1\U0002ceb0-\U0002ebe0\U0002f800-\U0002fa1d\U00030000-\U0003134a\U00031350-\U000323af"          # generated from Python's Unicode data by name (98406 code points); tests re-check it against the data
HIRAGANA = "\u3041-\u3096\u309d-\u309f\U0001b001\U0001b11f\U0001b132\U0001b150-\U0001b152"          # generated from Python's Unicode data by name (95 code points); tests re-check it against the data
KATAKANA = "\u30a1-\u30fa\u30fc-\u30ff\u31f0-\u31ff\uff66-\uff9d\U0001aff0-\U0001aff3\U0001aff5-\U0001affb\U0001affd-\U0001affe\U0001b000\U0001b120-\U0001b122\U0001b155\U0001b164-\U0001b167"          # generated from Python's Unicode data by name (188 code points); tests re-check it against the data
BOPOMOFO = "\u3105-\u312f\u31a0-\u31b3\u31b8-\u31ba\u31bc-\u31bf"          # generated from Python's Unicode data by name (70 code points); tests re-check it against the data
KANA_MARKS = "\u3099-\u309c\uff9e\uff9f"                                              # voiced and semi-voiced marks: joined by NFC/NFKC
CJK = HAN + HIRAGANA + KATAKANA + BOPOMOFO                                              # every character that is its own reading unit (no spaces between words)
CJK_PUNCT = ("\u3001-\u3004\u3008-\u3020\u3030\u3036-\u3037\u303d-\u303f\u30fb\uff01-\uff0f\uff1a-\uff20\uff3b-\uff40\uff5b-\uff65\ufe10-\ufe19\ufe30-\ufe6f")   # separators, not units
INVISIBLE = re.compile("[\u00ad\u200b\u2060\ufeff\x00-\x08\x0b\x0e-\x1f\u200e\u200f\u202a-\u202e\ufe00-\ufe0f\U000e0100-\U000e01ef]")   # soft hyphen, zero-width, byte-order mark, controls, bidi marks
_UNIT = re.compile(rf"[{CJK}]|[^\s{CJK}{CJK_PUNCT}]+")

def units(t: str) -> list[str]:
    """Reading units. Chinese and Japanese have no spaces between words, so each character is one unit. Korean uses spaces, so its words are units."""
    return _UNIT.findall(unicodedata.normalize("NFC", t))

def ulen(t: str) -> int: return len(_UNIT.findall(unicodedata.normalize("NFC", t)))

def is_cjk(t: str) -> bool:
    letters = [ch for ch in t if ch.isalpha()]
    return bool(letters) and sum(1 for ch in letters if re.match(rf"[{CJK}]", ch)) / len(letters) > 0.3

def join_units(us: list[str]) -> str:
    out = []
    for i, u in enumerate(us):
        if i and not (re.match(rf"[{CJK}]", us[i - 1]) and re.match(rf"[{CJK}]", u)): out.append(" ")
        out.append(u)
    return "".join(out)

SIMPLIFIED = "们这个国学说时来为会发现问题让产业动长门东车书马鸟鱼机关实进无点开间见专务两号码数据术习网络计"
TRADITIONAL = "們這個國學說時來為會發現問題讓產業動長門東車書馬鳥魚機關實進無點開間見專務兩號碼數據術習網絡計"

def script_stats(t: str) -> dict:
    t = unicodedata.normalize("NFKC", t); n = lambda cls: len(re.findall(f"[{cls}]", t))
    return {"han": n(HAN), "hiragana": n(HIRAGANA), "katakana": n(KATAKANA), "hangul": n("\uac00-\ud7af\u1100-\u11ff\u3130-\u318f"), "bopomofo": n(BOPOMOFO), "latin": len(re.findall(r"[^\W\d_]", re.sub(f"[{CJK}\uac00-\ud7af]", "", t)))}

def script_of(t: str) -> str:
    """The dominant non-Latin script, if it is a real share of the letters. Reference lists and URLs are Latin, so the share can be modest."""
    st = script_stats(t); kana = st["hiragana"] + st["katakana"]; tot = sum(st.values())
    if not tot or (st["han"] + kana + st["hangul"] + st["bopomofo"]) / tot < 0.15: return ""
    if st["hangul"] > st["han"] + kana: return "Korean"
    if kana > 0.1 * (kana + st["han"]): return "Japanese"
    return "Chinese"

def script_detail(t: str) -> str:
    """One line: which script, and the shares that matter (kanji, hiragana, katakana for Japanese; simplified or traditional for Chinese)."""
    sc = script_of(t)
    if not sc: return ""
    st = script_stats(t); tot = sum(st.values()); pct = lambda k: f"{100 * st[k] / tot:.0f}%"
    if sc == "Japanese": return f"Japanese (kanji {pct('han')}, hiragana {pct('hiragana')}, katakana {pct('katakana')}; each character is one unit)"
    if sc == "Korean": return f"Korean (hangul {pct('hangul')}; words between spaces are the units)"
    simp = sum(t.count(ch) for ch in SIMPLIFIED); trad = sum(t.count(ch) for ch in TRADITIONAL)
    form = "simplified" if simp > 3 * trad else ("traditional" if trad > 3 * simp else ("mixed or unclear" if simp + trad else "form unclear"))
    return f"Chinese ({form}, hanzi {pct('han')}; each character is one unit). A quote must use the same form as the source: simplified and traditional are not converted"

def strip_invisible(t: str) -> str:
    """NFC (joins Hangul jamo and base+accent pairs) and drop characters nobody can see: soft hyphens, zero-width spaces, controls, bidi marks."""
    return INVISIBLE.sub("", unicodedata.normalize("NFC", t))

def ws(s: str) -> str:
    """Collapse whitespace only. Document text keeps its curly quotes and dashes: that is what the author wrote."""
    return re.sub(r"\s+", " ", s).strip()

def norm(s):
    """Whitespace-collapse AND fold typography (curly quotes, dashes, ligatures) so a quote typed in ASCII still matches."""
    return re.sub(r"\s+", " ", s.translate(_FOLD)).strip()

LAYOUT = False        # set by extract --layout. Default is reading order: two-column PDFs stay contiguous.

from html.parser import HTMLParser

_SKIP_TAGS = {"script", "style", "noscript", "svg", "head", "nav", "header", "footer", "aside", "form", "button", "template", "select", "iframe", "canvas"}
_VOID = {"br", "img", "hr", "input", "meta", "link", "source", "area", "base", "col", "embed", "param", "track", "wbr"}
_BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article", "blockquote", "figcaption", "ul", "ol", "dl", "dt", "dd", "main", "figure", "details", "summary"}
_REL_HEAD = re.compile(r"(?i)^(related (articles?|content|posts?|reading|stories|resources)|keep reading|read next|more from .{0,40}|you (might|may) also like|further reading|latest (news|posts))$")
_JUNK_ATTR = re.compile(r"(?i)(^|[\s_-])(cookie|newsletter|breadcrumb|sidebar|social|promo|banner|menu|skip-link)($|[\s_-])")
_BOILER = {"skip to main content", "copy", "share", "see more...", "view more", "read more", "subscribe", "back to top", "copy link", "copied"}

class _HTMLText(HTMLParser):
    """Readable text from a web page: no scripts, menus, footers, related-article blocks. Tables and images are kept as markers."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.paras, self.art, self.cur = [], [], [], []
        self.in_pre = False; self.pre = []; self.head = None; self.images = 0
        self.table = None; self.row = None; self.cell = None

    def _skipping(self): return any(e["skip"] for e in self.stack)
    def _in_content(self): return any(e["tag"] in ("article", "main") for e in self.stack)
    def _emit(self, text):
        t = text.strip()
        if not t or t.lower() in _BOILER: return
        self.paras.append(t)
        if self._in_content(): self.art.append(t)
    def _flush(self):
        if self.cur: self._emit(re.sub(r"[ \t\r\f\v\n]+", " ", "".join(self.cur))); self.cur = []

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        parent_killed = any(e.get("kill") for e in self.stack)
        label = " ".join(a.get(k, "") for k in ("class", "id", "aria-label"))
        skip = (tag in _SKIP_TAGS or parent_killed or a.get("role", "") in ("navigation", "banner", "contentinfo", "complementary")
                or a.get("aria-hidden") == "true" or "hidden" in a or bool(_JUNK_ATTR.search(label)))
        if tag == "img" and not skip and not self._skipping():
            w = a.get("width", ""); 
            if not (w.isdigit() and int(w) < 64):
                self.images += 1; self._flush(); alt = norm(a.get("alt", "")); self._emit(f"[IMAGE: {alt}]" if alt else "[IMAGE]")
        if tag == "br" and not self._skipping(): self.cur.append("\n")
        if tag in _VOID: return
        if tag in _BLOCK and not self._skipping(): self._flush()
        if tag == "table" and not self._skipping(): self._flush(); self.table = []
        elif tag == "tr" and self.table is not None: self.row = []; self.table.append(self.row)
        elif tag in ("td", "th") and self.row is not None: self.cell = []; self.row.append(self.cell)
        if tag == "pre" and not self._skipping(): self._flush(); self.in_pre = True; self.pre = []
        if re.fullmatch(r"h[1-6]", tag) and not self._skipping(): self.head = []
        self.stack.append({"tag": tag, "skip": skip, "kill": False})

    def handle_endtag(self, tag):
        if tag in _VOID: return
        idx = next((i for i in range(len(self.stack) - 1, -1, -1) if self.stack[i]["tag"] == tag), None)
        if idx is None: return
        skipping = any(e["skip"] for e in self.stack[:idx + 1])
        del self.stack[idx:]
        if skipping: return
        if tag in ("td", "th"): self.cell = None
        elif tag == "tr": self.row = None
        elif tag == "table" and self.table is not None:
            rows = [" | ".join(norm(" ".join(c)) for c in r) for r in self.table if r]
            if rows: self._emit("[TABLE]\n" + "\n".join(rows) + "\n[/TABLE]")
            self.table = None
        elif tag == "pre" and self.in_pre:
            self.in_pre = False; code = "".join(self.pre).strip("\n")
            if code.strip(): self._emit(code)
        elif re.fullmatch(r"h[1-6]", tag) and self.head is not None:
            ht = norm("".join(self.head)); self.head = None
            if _REL_HEAD.match(ht) and self.stack: self.stack[-1]["kill"] = True; self.cur = []; return   # drop this heading and the rest of its block
        if tag in _BLOCK: self._flush()

    def handle_data(self, data):
        if self._skipping(): return
        if self.head is not None: self.head.append(data)
        if self.in_pre: self.pre.append(data)
        elif self.cell is not None: self.cell.append(data)
        else: self.cur.append(data)

def html_extract(raw: str) -> dict:
    """{'title', 'text', 'images'} for a web page. Uses the page's <article>/<main> when it holds real content."""
    import html as _h
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", raw)
    title = norm(_h.unescape(re.sub(r"<[^>]+>", "", m.group(1)))) if m else ""
    ps = _HTMLText(); ps.feed(raw); ps.close(); ps._flush()
    full, art = "\n\n".join(ps.paras), "\n\n".join(ps.art)
    use = art if ulen(art) >= 200 else full
    return {"title": title, "text": use, "images": ps.images if use is full else sum(1 for x in ps.art if x.startswith("[IMAGE"))}

def html_to_text(raw: str) -> tuple[str, str]:
    d = html_extract(raw); return d["title"], d["text"]

def html_elements(p: pathlib.Path) -> list[dict]:
    n = html_extract(rtext(p))["images"]
    return [{"id": "F01", "kind": "figure", "label": f"Images x{n}", "page": 0, "no_render": True}] if n else []

def sniff_error(p: pathlib.Path) -> str:
    """The reader is chosen by the file's extension. A PDF named .txt would be read as raw bytes, and the noise could be 'read' and marked. Check what the file IS."""
    if p.is_dir() or not p.exists(): return ""
    head = p.read_bytes()[:4096]; ext = p.suffix.lower()
    if head.startswith(b"%PDF-") and ext != ".pdf": return f"{p.name} is a PDF but is named {ext or 'without an extension'}. Rename it to .pdf"
    if head.startswith(b"PK\x03\x04") and ext not in OFFICE and ext not in (".zip", ".epub", ".odt", ".ods", ".odp", ".xlsm", ".jar", ".whl"): return f"{p.name} is a zip file (Office, EPUB or archive) but is named {ext or 'without an extension'}. Rename it"
    if ext in (".txt", ".md", ".rst", ".log", ".csv", ".tsv", ".json", ".jsonl", ".html", ".htm", ".eml") and b"\0" in head: return f"{p.name} holds binary bytes, not text. It was not read"
    return ""

def load_text(p: pathlib.Path) -> str:
    if p.is_dir(): return bundle_cached(p)["text"]
    if p.suffix.lower() in (".html", ".htm"): return html_to_text(rtext(p))[1]
    if p.suffix.lower() in OFFICE: return doc_of(p)["text"]
    if p.suffix.lower() in (".csv", ".tsv"): return read_csv_file(p)
    if p.suffix.lower() in (".json", ".jsonl"): return read_json_file(p)
    if p.suffix.lower() in (".eml", ".mbox"): return email_of(p)["text"]
    if p.suffix.lower() in (".sql", ".proto", ".graphql", ".gql", ".yaml", ".yml"):
        t = rtext(p); idx = code_index(t, p.suffix.lower()); return (idx + "\n\n" + t) if idx else t
    if p.suffix.lower() == ".pdf":
        r = run(["pdftotext"] + (["-layout"] if LAYOUT else []) + [str(p), "-"])
        if r.returncode: sys.exit(f"pdftotext failed: {r.stderr[:200]}")
        return r.stdout
    return rtext(p)

REF_HEAD = re.compile(r"(?im)^[ \t]*(?:\d+\.?[ \t]+)?(references|bibliography|works cited|literature cited|literatur|参考文献|参考资料|参照文献|참고문헌|참고 문헌)[ \t]*:?[ \t]*$")
REF_ITEM = re.compile(r"(?m)^[ \t]*\[(\d{1,3})\][ \t]+\S")

def split_refs(text: str):
    """(body, reference_text). The reference list is cut off only when it is the clear tail: a heading, or a run of [n] entries, in the last 45%, 150+ words."""
    n = len(text); cut = None
    for m in REF_HEAD.finditer(text):
        if m.start() > n * 0.55: cut = m.start()                          # the LAST such heading wins
    if cut is None:
        items = [m for m in REF_ITEM.finditer(text) if m.start() > n * 0.55]
        first = next((m for m in items if m.group(1) == "1"), None)
        if first and len(items) >= 5: cut = first.start()
    if cut is None: return text, ""
    tail = text[cut:]
    if ulen(tail) < 150: return text, ""
    return text[:cut].rstrip(), tail

def split_long(para: str) -> list[str]:
    if ulen(para) <= CHUNK_WORDS:
        return [para]
    lines, out, cur, n = para.split("\n"), [], [], 0
    for ln in lines:
        w = ulen(ln)
        if cur and n + w > CHUNK_WORDS // 2:
            out.append("\n".join(cur)); cur, n = [], 0
        cur.append(ln); n += w
    if cur: out.append("\n".join(cur))
    final = []
    for o in out:                                   # a single enormous line: cut by units (Chinese and Japanese have no spaces to cut at)
        us = units(o)
        final += [join_units(us[i:i + CHUNK_WORDS // 2]) for i in range(0, len(us), CHUNK_WORDS // 2)] if len(us) > CHUNK_WORDS else [o]
    return final

def chunk(text: str) -> list[str]:
    paras = [q for x in re.split(r"\n\s*\n", text) if x.strip() for q in split_long(x)]
    out, cur, n = [], [], 0
    for para in paras:
        w = ulen(para)
        if cur and n + w > CHUNK_WORDS:
            out.append("\n\n".join(cur)); cur, n = [], 0
        cur.append(para); n += w
    if cur: out.append("\n\n".join(cur))
    while len(out) > 1 and ulen(out[-1]) < 150:       # a tiny last chunk makes the 'last third' quote check meaningless
        last = out.pop(); out[-1] = out[-1] + "\n\n" + last
    return out

def ledger_path(o): return pathlib.Path(o) / "ledger.json"
HASH_DIR = re.compile(r"[0-9a-f]{16}")

def home_error(o) -> str:
    """A cache folder is named after the source's hash. If its meta holds a different hash, another source's text was put in it (red team: a decoy file extracted into the real folder)."""
    p = pathlib.Path(o)
    if not HASH_DIR.fullmatch(p.name) or not (p / "meta.json").exists(): return ""
    sha = json.loads(rtext(p / "meta.json")).get("sha256", "")
    return "" if not sha or sha[:16] == p.name else f"folder {p.name} holds the text of a different source (hash {sha[:16]}). The cache was overwritten. Delete the folder and run `rtplz read` again"

def load(o):
    err = home_error(o)
    if err: sys.exit("REFUSE: " + err)
    d = json.loads(rtext(ledger_path(o)))
    if not isinstance(d, dict) or not isinstance(d.get("chunks"), list) or any(not isinstance(c, dict) or not re.fullmatch(r"[a-z]\d{3}", str(c.get("id", ""))) for c in d["chunks"]):
        sys.exit("REFUSE: the ledger holds a chunk id that is not of the form c001, or has no chunk list. The ledger was changed")
    return d
def save(o, d): wtext(ledger_path(o), json.dumps(d, indent=1))
PIN: dict = {}        # verify reads every chunk file ONCE and checks those bytes everywhere: a file swapped during the run cannot pass one check and fail another

def chunk_text(o, cid):
    if (str(o), cid) in PIN: return PIN[(str(o), cid)].decode("utf-8", errors="replace")
    return rtext(pathlib.Path(o) / "chunks" / f"{cid}.txt")

def cmd_extract(a):
    global LAYOUT
    LAYOUT = a.layout
    src = find_file(a.file, allow_dir=True)
    if sniff_error(src): sys.exit("REFUSE: " + sniff_error(src))
    text = load_text(src)
    out = pathlib.Path(a.outdir) if a.outdir else CACHE / sha_of(src)[:16]
    if HASH_DIR.fullmatch(out.name) and out.name != sha_of(src)[:16]:
        sys.exit(f"REFUSE: folder {out.name} is named after another source's hash. A cache folder holds only the source it is named after. Leave out the output folder, or pick another name")
    if (out / "ledger.json").exists() and not a.force:
        sys.exit(f"CACHED at {out}. Same bytes already extracted. Use recall, or --force to redo.")
    if ulen(text) > MAX_WORDS:
        sys.exit(f"REFUSE: {src.name} has {ulen(text):,} words (limit {MAX_WORDS:,}, about {int(MAX_WORDS * 1.3):,} tokens). A partial read would fake coverage. Split it, search it with a tool, or raise RR_MAX_WORDS on purpose.")
    floor = 200 if src.suffix.lower() == ".pdf" else 40
    if ulen(text) < floor:
        sys.exit(f"REFUSE: under {floor} words extracted. A scanned PDF needs OCR first. A web page built by JavaScript needs a saved, rendered copy. Do not summarise.")
    (out / "chunks").mkdir(parents=True, exist_ok=True)
    warn = []
    if "(cid:" in text: warn.append("font glyphs lost: '(cid:' found. Equations and symbols may be missing.")
    if len(re.findall(r"[^\x00-\x7f]", text)) > 0.05 * len(text) and not script_of(text): warn.append("over 5% non-ASCII: check maths and ligatures.")
    if re.search(r"[a-z]- [a-z]", text) and not script_of(text): warn.append("hyphen line-breaks present: quotes may need a space after '-'.")
    if src.suffix.lower() == ".pdf":
        info = run(["pdfinfo", str(src)]).stdout
        m = re.search(r"Pages:\s+(\d+)", info)
        if m and ulen(text) / int(m.group(1)) < 150:
            warn.append(f"only {ulen(text)/int(m.group(1)):.0f} words/page over {m.group(1)} pages: text may be missing (images, scans, tables). Check before trusting coverage.")
    n_inv = len(INVISIBLE.findall(text)); text = strip_invisible(text)
    sc = script_detail(text)
    if sc: print(f"script: {sc}")
    if n_inv: print(f"note: removed {n_inv} invisible characters (soft hyphens, zero-width spaces, controls)")
    pua = len(re.findall("[\ue000-\uf8ff\U000f0000-\U0010ffff]", text))
    if pua > max(5, 0.002 * len(text)): warn.append(f"{pua} private-use characters: an icon font or glyphs the PDF could not map to text. Those symbols are not readable here.")
    if text.count("\ufffd") > max(5, 0.005 * len(text)): warn.append("many unmapped characters (U+FFFD). For Chinese, Japanese or Korean PDFs install poppler-data (Linux: apt install poppler-data), then extract again.")
    for w in warn: print("WARN", w)
    refs = ""
    if a.refs == "skip": text, refs = split_refs(text)
    chunks = chunk(text); prose = len(chunks); els = []; tchunks = []; fchunks = []; qchunks = []
    if src.is_dir(): els = bundle_cached(src)["elements"]
    if src.suffix.lower() in OFFICE: els = doc_elements(src)
    if src.suffix.lower() in (".html", ".htm"): els = html_elements(src)
    if src.suffix.lower() in (".eml", ".mbox") and email_of(src)["attachments"]:
        els = [{"id": "F01", "kind": "figure", "label": f"Attachments x{email_of(src)['attachments']}", "page": 0, "no_render": True}]
    if src.suffix.lower() == ".pdf":
        els = inventory(src)
        for w in sorted(INV_WARN): print("WARN", w)
        have = {e["label"] for e in els}
        loose = {("Table " if m.group(1) == "Table" else "Fig ") + m.group(2) for m in
                 re.finditer(r"(?m)^(Table|Figure|Fig\.)\s*(\d+)\b", "\n".join(pdf_pages(src)))} - have
        if loose: print("WARN possible captions not matched (name them under 'Not read:' if unseen): " + ", ".join(sorted(loose)[:15]))
        if a.tables == "read": tchunks = table_chunks(src, els)
        fchunks = figure_text_chunks(src, els) if a.figure_text == "on" else []
        qchunks = equation_text_chunks(src, els) if a.equation_text == "on" else []
    if refs: els = els + [{"id": "R01", "kind": "skipped", "label": "Reference list", "page": 0, "no_render": True, "why": f"{ulen(refs):,} words skipped on purpose: they carry no claims of this source. Read them with: extract --force --refs read"}]
    ids = [f"c{i:03d}" for i in range(1, prose + 1)] + [f"t{i:03d}" for i in range(1, len(tchunks) + 1)] + [f"f{i:03d}" for i in range(1, len(fchunks) + 1)] + [f"q{i:03d}" for i in range(1, len(qchunks) + 1)]
    allc = chunks + tchunks + fchunks + qchunks
    for cid, c in zip(ids, allc): wtext(out / "chunks" / f"{cid}.txt", c)
    chunk_sha = {cid: hashlib.sha256((out / "chunks" / f"{cid}.txt").read_bytes()).hexdigest()[:16] for cid in ids}
    wtext(out / "meta.json", json.dumps({"source": str(src.resolve()), "sha256": sha_of(src), "title": title_of(src, text),
        "title_key": title_key(title_of(src, text)), "url": url_of(src), "hints": hints(src, text), "facts": source_facts(src, text), "tools": dict(TOOLS_USED), "chunk_sha": chunk_sha,
        "opts": {k: getattr(a, k, None) for k in ("layout", "refs", "tables", "figure_text", "equation_text", "visual")}}, indent=1))
    print("work dir:", out)
    d = {"source": src.name, "sha256": sha_of(src), "words": sum(ulen(c) for c in allc), "script": script_of(text),
         "chunks": [{"id": i, "words": ulen(c), "quote": "", "gist": ""} for i, c in zip(ids, allc)], "elements": els}
    d["salt"] = secrets.token_hex(8)
    for e in els:
        e["anchors"] = [hashlib.sha256((d["salt"] + t).encode()).hexdigest()[:16] for t in e.pop("anchors_raw", [])]
    save(out, d)
    if a.visual and els: render_pages(out, d, str(src.resolve())); save(out, d)
    print(f"{len(allc)} chunks ({prose} text + {len(tchunks)} table pages + {len(fchunks)} figure texts + {len(qchunks)} equation texts), {d['words']} words. Read and mark each.")
    print_elements(out, d)
    if els and not a.visual and any(e["kind"] not in ("table", "skipped") for e in els):
        print("figures/equations: NOT READ until you run: render, open each image, then view. Notes must list them under 'Not read:'.")


CACHE = pathlib.Path(os.environ.get("RR_CACHE", pathlib.Path.home() / ".claude" / "readthisplz-cache"))
MAX_WORDS = int(os.environ.get("RR_MAX_WORDS", "300000"))   # about 400k tokens. Over this the tool REFUSES: a partial read would fake coverage.
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".ico", ".svg"}
AV_EXTS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
ARCHIVE_EXTS = {".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".bz2", ".xz"}
TEXTY = {".txt", ".md", ".log", ".out", ".sql", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".xml", ".graphql", ".gql", ".proto", ".jsonl", ".json",
         ".eml", ".mbox", ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".java", ".kt", ".c", ".h", ".cc", ".cpp", ".hpp", ".cs", ".rb", ".php",
         ".swift", ".sh", ".bash", ".zsh", ".ps1", ".bat", ".css", ".scss", ".tf", ".lua", ".r", ".scala", ".gradle", ".mk", ".rst", ".tex", ".org", ".vue", ".svelte"}

SCAN_EXTS = {".pdf", ".html", ".htm", ".docx", ".pptx", ".odt", ".epub", ".rtf", ".csv", ".tsv", ".xlsx", ".txt", ".md", ".eml", ".mbox"}   # scan lists documents, not source files
EXTS = {".pdf", ".html", ".htm", ".docx", ".pptx", ".odt", ".epub", ".rtf", ".csv", ".tsv", ".xlsx"} | TEXTY

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}
SEARCH_ROOTS = ["~/Downloads", "~/Documents", "~/Desktop"]


# ---------------------------------------------------------------- documents (stdlib only) and URLs
OFFICE = {".docx", ".pptx", ".odt", ".epub", ".rtf", ".xlsx"}
ZIP_MEMBER_MAX = 40 * 1024 * 1024

def _zread(z, name: str) -> bytes:
    info = z.getinfo(name)
    if info.file_size > ZIP_MEMBER_MAX: sys.exit(f"REFUSE: '{name}' inside the file is over {ZIP_MEMBER_MAX // 2**20} MB. Not opening it.")
    return z.read(name)

def _xml(data: bytes):
    import xml.etree.ElementTree as ET
    if b"<!ENTITY" in data or b"<!DOCTYPE" in data[:2000] and b"[" in data[:2000].split(b">")[0]:
        sys.exit("REFUSE: the document's XML declares entities. That can be a decompression bomb. Not parsing it.")
    return ET.fromstring(data)

def _local(tag: str) -> str: return tag.rsplit("}", 1)[-1]

def _wtext(p) -> str:
    """Text of one Word paragraph, in document order: runs, tabs and line breaks."""
    out = []
    for e in p.iter():
        t = _local(e.tag)
        if t == "t": out.append(e.text or "")
        elif t == "tab": out.append("\t")
        elif t == "br": out.append("\n")
    return "".join(out)

def _docx(z):
    root = _xml(_zread(z, "word/document.xml")); body = next(c for c in root if _local(c.tag) == "body")
    def para(p): return ws(_wtext(p))
    def block(e):
        t = _local(e.tag)
        if t == "p": return para(e)
        if t == "tbl":
            rows = []
            for tr in e.iter():
                if _local(tr.tag) == "tr":
                    rows.append(" | ".join(ws(" ".join(para(p) for p in tc.iter() if _local(p.tag) == "p")) for tc in tr if _local(tc.tag) == "tc"))
            return "[TABLE]\n" + "\n".join(rows) + "\n[/TABLE]"
        return ""
    parts = [x for x in (block(c) for c in body) if x]
    if "word/footnotes.xml" in z.namelist():
        fr = _xml(_zread(z, "word/footnotes.xml")); fn = [para(p) for p in fr.iter() if _local(p.tag) == "p"]
        parts += ["[FOOTNOTES]"] + [x for x in fn if x]
    imgs = [n for n in z.namelist() if n.startswith("word/media/")]
    return "\n\n".join(parts), imgs, "docProps/core.xml"

def _pptx(z):
    slides = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.search(r"(\d+)\.xml", n).group(1)))
    parts = []
    for n in slides:
        root = _xml(_zread(z, n)); k = re.search(r"(\d+)\.xml", n).group(1)
        paras = [ws("".join((t.text or "") for t in p.iter() if _local(t.tag) == "t")) for p in root.iter() if _local(p.tag) == "p"]
        parts.append(f"Slide {k}:\n" + "\n".join(x for x in paras if x))
        nn = f"ppt/notesSlides/notesSlide{k}.xml"
        if nn in z.namelist():
            nr = _xml(_zread(z, nn)); notes = [ws("".join((t.text or "") for t in p.iter() if _local(t.tag) == "t")) for p in nr.iter() if _local(p.tag) == "p"]
            notes = [x for x in notes if x and not x.isdigit()]
            if notes: parts.append(f"Slide {k} notes:\n" + "\n".join(notes))
    return "\n\n".join(parts), [n for n in z.namelist() if n.startswith("ppt/media/")], "docProps/core.xml"

def _odt(z):
    root = _xml(_zread(z, "content.xml")); out = []
    for e in root.iter():
        t = _local(e.tag)
        if t in ("p", "h"): out.append(ws("".join(x for x in _odt_text(e))))
    return "\n\n".join(x for x in out if x), [n for n in z.namelist() if n.startswith("Pictures/")], "meta.xml"

def _odt_text(e):
    if e.text: yield e.text
    for c in e:
        t = _local(c.tag)
        if t == "s": yield " "
        elif t == "tab": yield "\t"
        elif t == "line-break": yield "\n"
        else: yield from _odt_text(c)
        if c.tail: yield c.tail

def _epub(z):
    cont = _xml(_zread(z, "META-INF/container.xml")); opf_path = next(e.get("full-path") for e in cont.iter() if _local(e.tag) == "rootfile")
    opf = _xml(_zread(z, opf_path)); base = opf_path.rsplit("/", 1)[0] + "/" if "/" in opf_path else ""
    man = {e.get("id"): (e.get("href"), e.get("media-type", "")) for e in opf.iter() if _local(e.tag) == "item"}
    order = [man[e.get("idref")] for e in opf.iter() if _local(e.tag) == "itemref" and e.get("idref") in man]
    parts = []
    for href, mt in order:
        if "html" in mt or href.lower().endswith((".xhtml", ".html", ".htm")):
            name = urllib.parse.unquote(base + href)
            if name in z.namelist(): parts.append(html_to_text(_zread(z, name).decode("utf-8", "replace"))[1])
    return "\n\n".join(x for x in parts if x.strip()), [base + h for h, mt in man.values() if mt.startswith("image/")], opf_path

def _rtf(raw: str) -> str:
    t = re.sub(r"\\'([0-9a-fA-F]{2})", lambda m: bytes([int(m.group(1), 16)]).decode("cp1252", "replace"), raw)
    t = re.sub(r"\\u(-?\d+)\??", lambda m: chr(int(m.group(1)) % 65536), t)
    t = re.sub(r"\{\\\*[^{}]*\}|\{\\(?:fonttbl|colortbl|stylesheet|info)[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", " ", t)
    t = re.sub(r"\\(par|line|row)\b ?", "\n", t); t = re.sub(r"\\(tab|cell)\b ?", "\t", t)
    t = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", t); t = re.sub(r"[{}]", "", t); t = re.sub(r"\\(.)", r"\1", t)
    return "\n\n".join(ws(x) for x in re.split(r"\n+", t) if x.strip())

def _meta(z, name: str) -> dict:
    out = {}
    if name and name in z.namelist():
        try: root = _xml(_zread(z, name))
        except SystemExit: return out
        for e in root.iter():
            k = _local(e.tag)
            if k in ("title", "modified", "created", "revision", "date", "creation-date", "version") and (e.text or "").strip(): out[k] = e.text.strip()
    return out

def read_document(p: pathlib.Path) -> dict:
    """{'text', 'title', 'images', 'meta'} for docx / pptx / odt / epub / rtf. Standard library only."""
    import zipfile
    sx = p.suffix.lower()
    if sx == ".xlsx": return read_xlsx(p)
    if sx == ".rtf": return {"text": _rtf(rtext(p)), "title": "", "images": [], "meta": {}}
    try: z = zipfile.ZipFile(p)
    except zipfile.BadZipFile: sys.exit(f"REFUSE: {p.name} is not a valid {sx[1:]} file (not a zip archive).")
    with z:
        try: text, imgs, mname = {".docx": _docx, ".pptx": _pptx, ".odt": _odt, ".epub": _epub}[sx](z)
        except KeyError as e: sys.exit(f"REFUSE: {p.name} is missing a required part ({e}). Is it really a {sx[1:]}?")
        meta = _meta(z, mname)
    return {"text": text, "title": ws(meta.get("title", "")), "images": imgs, "meta": meta}

# ---------------------------------------------------------------- data sets: CSV, TSV, XLSX (stdlib only)
MAX_ROWS = int(os.environ.get("RR_MAX_ROWS", "20000"))      # rows per sheet. Over this the tool REFUSES: a silent cut would fake coverage.
DATA = {".csv", ".tsv", ".xlsx"}

def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref.upper()).group(0); n = 0
    for ch in letters: n = n * 26 + ord(ch) - 64
    return n - 1

def _render_table(name: str, rows: list[list[str]], note: str = "") -> str:
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows: return f"[DATASET {name}: empty]"
    cols = max(len(r) for r in rows); head = rows[0] + [""] * (cols - len(rows[0]))
    lines = [f"[DATASET {name}: {len(rows)} rows x {cols} columns{note}]", "columns: " + " | ".join(ws(c) for c in head)]
    lines += [" | ".join(ws(c) for c in r + [""] * (cols - len(r))) for r in rows[1:]]
    return "\n".join(lines)

def read_csv_file(p: pathlib.Path) -> str:
    import csv, io
    raw = p.read_bytes()
    try: text = raw.decode("utf-8-sig")
    except UnicodeDecodeError: text = raw.decode("cp1252", "replace")
    delim = "\t" if p.suffix.lower() == ".tsv" else ","
    if p.suffix.lower() == ".csv":
        try: delim = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|").delimiter
        except csv.Error: pass
    csv.field_size_limit(10 ** 7); rows = []
    for r in csv.reader(io.StringIO(text, newline=""), delimiter=delim):
        rows.append(r)
        if len(rows) > MAX_ROWS + 1: sys.exit(f"REFUSE: {p.name} has more than {MAX_ROWS:,} rows. Reading them all would cost a fortune and a partial read would fake coverage. Use a data tool, or raise RR_MAX_ROWS on purpose.")
    return _render_table(p.stem, rows, f", delimiter {delim!r}")

def _shared_strings(z) -> list[str]:
    if "xl/sharedStrings.xml" not in z.namelist(): return []
    root = _xml(_zread(z, "xl/sharedStrings.xml"))
    return ["".join(t.text or "" for t in si.iter() if _local(t.tag) == "t") for si in root if _local(si.tag) == "si"]

def read_xlsx(p: pathlib.Path) -> dict:
    import zipfile
    try: z = zipfile.ZipFile(p)
    except zipfile.BadZipFile: sys.exit(f"REFUSE: {p.name} is not a valid xlsx file (not a zip archive).")
    with z:
        try:
            wb = _xml(_zread(z, "xl/workbook.xml")); rels = _xml(_zread(z, "xl/_rels/workbook.xml.rels"))
        except KeyError as e: sys.exit(f"REFUSE: {p.name} is missing a required part ({e}). Is it really an xlsx?")
        target = {r.get("Id"): r.get("Target", "") for r in rels}; strings = _shared_strings(z); parts = []
        for sh in (e for e in wb.iter() if _local(e.tag) == "sheet"):
            rid = next((v for k, v in sh.attrib.items() if k.endswith("}id")), ""); t = target.get(rid, "")
            path = t.lstrip("/") if t.startswith("/") else "xl/" + t
            if path not in z.namelist(): parts.append(f"[SHEET {sh.get('name')}: missing part {path}]"); continue
            rows = []
            for row in _xml(_zread(z, path)).iter():
                if _local(row.tag) != "row": continue
                cells = {}
                for c in row:
                    if _local(c.tag) != "c": continue
                    v = next((x for x in c if _local(x.tag) == "v"), None); typ = c.get("t", ""); val = ""
                    if typ == "s" and v is not None and (v.text or "").isdigit(): val = strings[int(v.text)] if int(v.text) < len(strings) else ""
                    elif typ == "inlineStr": val = "".join(t.text or "" for t in c.iter() if _local(t.tag) == "t")
                    elif typ == "b": val = "TRUE" if v is not None and v.text == "1" else "FALSE"
                    elif v is not None: val = v.text or ""
                    if val != "": cells[_col_index(c.get("r", "A1"))] = val
                if cells: rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
                if len(rows) > MAX_ROWS + 1: sys.exit(f"REFUSE: sheet '{sh.get('name')}' has more than {MAX_ROWS:,} rows. A partial read would fake coverage. Use a data tool, or raise RR_MAX_ROWS on purpose.")
            hid = ", HIDDEN sheet" if sh.get("state") in ("hidden", "veryHidden") else ""
            parts.append(_render_table(f"{sh.get('name')}", rows, hid))
        names = z.namelist(); media = [n for n in names if n.startswith("xl/media/")]; charts = [n for n in names if re.match(r"xl/charts/chart\d+\.xml", n)]
        meta = _meta(z, "docProps/core.xml")
    return {"text": "\n\n".join(parts), "title": norm(meta.get("title", "")), "images": media + charts, "meta": meta}

# ---------------------------------------------------------------- email, chat exports, logs, API and database documents
def refuse_if_not_readable(p: pathlib.Path):
    sx = p.suffix.lower()
    if sx in IMAGE_EXTS: sys.exit(f"REFUSE: {p.name} is an image. This tool reads text. Open it with an agent that can look at images, and mention it in your notes as 'Not read'.")
    if sx in AV_EXTS: sys.exit(f"REFUSE: {p.name} is audio or video. This tool does not transcribe. Give it a transcript, or a text document that holds the link, and read that.")
    if sx in ARCHIVE_EXTS: sys.exit(f"REFUSE: {p.name} is an archive. Unpack it into a folder first, then read the folder.")
    if sx not in EXTS:
        try: head = p.read_bytes()[:4096]
        except OSError: return
        if b"\x00" in head: sys.exit(f"REFUSE: {p.name} looks like a binary file, not text.")

def render_json_value(v, depth=0) -> str:
    return json.dumps(v, indent=1, ensure_ascii=False, default=str)

def _msg_text(t) -> str:
    if isinstance(t, str): return t
    if isinstance(t, list): return "".join(x if isinstance(x, str) else str(x.get("text", "")) for x in t if isinstance(x, (str, dict)))
    return str(t or "")

def openapi_index(spec: dict) -> str:
    rows = []
    for path, item in sorted((spec.get("paths") or {}).items()):
        for m, op in (item or {}).items():
            if m.lower() in ("get", "post", "put", "delete", "patch", "head", "options") and isinstance(op, dict):
                rows.append(f"{m.upper():6} {path}  | {norm(str(op.get('summary') or op.get('operationId') or ''))[:80]}  | tags: {','.join(op.get('tags', [])[:3])}")
    schemas = list(((spec.get("components") or {}).get("schemas") or spec.get("definitions") or {}))
    head = f"[API INDEX: {(spec.get('info') or {}).get('title', 'untitled')} {(spec.get('info') or {}).get('version', '')} | {len(rows)} operations, {len(schemas)} schemas]"
    return "\n".join([head] + rows[:400] + ([f"... +{len(rows) - 400} more operations"] if len(rows) > 400 else []) + (["schemas: " + ", ".join(schemas[:80])] if schemas else []))

def read_json_file(p: pathlib.Path) -> str:
    raw = rtext(p)
    if p.suffix.lower() == ".jsonl":
        out = []
        for i, ln in enumerate(raw.splitlines(), 1):
            if ln.strip():
                try: out.append(f"[{i}] " + json.dumps(json.loads(ln), ensure_ascii=False))
                except ValueError: out.append(f"[{i}] {ln}")
        return "\n".join(out)
    try: v = json.loads(raw)
    except ValueError: return raw
    if isinstance(v, dict) and ("openapi" in v or "swagger" in v): return openapi_index(v) + "\n\n" + render_json_value(v)
    if isinstance(v, dict) and isinstance(v.get("messages"), list):                       # Telegram-style export
        lines = [f"[CHAT EXPORT: {v.get('name', p.stem)} | {len(v['messages'])} messages]"]
        lines += [f"{m.get('date', '')} {m.get('from', m.get('actor', ''))}: {_msg_text(m.get('text'))}".strip() for m in v["messages"] if isinstance(m, dict)]
        return "\n".join(lines)
    if isinstance(v, list) and v and all(isinstance(m, dict) and ("text" in m) and ("user" in m or "ts" in m or "from" in m) for m in v[:5]):   # Slack-style day file
        return "\n".join([f"[CHAT EXPORT: {p.stem} | {len(v)} messages]"] + [f"{m.get('ts', '')} {m.get('user_name') or m.get('user') or m.get('from', '')}: {_msg_text(m.get('text'))}" for m in v if isinstance(m, dict)])
    return render_json_value(v)

def _email_body(msg) -> str:
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None: return ""
    try: txt = part.get_content()
    except Exception: txt = ""
    return html_to_text(txt)[1] if part.get_content_type() == "text/html" else txt.strip()

def render_email(msg, label: str = "") -> tuple[str, int]:
    atts = [a.get_filename() or "unnamed" for a in msg.iter_attachments()]
    head = "\n".join(f"{k}: {norm(str(msg.get(k, '')))}" for k in ("From", "To", "Cc", "Date", "Subject") if msg.get(k))
    body = _email_body(msg)
    return f"{label}{head}\n\n{body}" + (f"\n\n[ATTACHMENTS NOT READ: {', '.join(atts)}]" if atts else ""), len(atts)

def read_email(p: pathlib.Path) -> dict:
    import email, email.policy, mailbox
    if p.suffix.lower() == ".eml":
        text, n = render_email(email.message_from_bytes(p.read_bytes(), policy=email.policy.default)); return {"text": text, "attachments": n, "messages": 1}
    box = mailbox.mbox(str(p)); parts, n, k = [], 0, 0
    for i, m in enumerate(box, 1):
        if i > 5000: sys.exit(f"REFUSE: {p.name} holds more than 5,000 messages. Export a smaller range.")
        msg = email.message_from_bytes(m.as_bytes(), policy=email.policy.default); t, na = render_email(msg, f"=== message {i} ===\n"); parts.append(t); n += na; k = i
    return {"text": "\n\n".join(parts), "attachments": n, "messages": k}

def code_index(text: str, sx: str) -> str:
    """A short index on top of schema / API definition files: what is defined, so the reader knows the shape before the detail."""
    if sx == ".sql":
        names = re.findall(r"(?is)create\s+(?:or\s+replace\s+)?(table|view|index|function|trigger|type)\s+(?:if\s+not\s+exists\s+)?([\w.\"`]+)", text)
        return f"[SCHEMA INDEX: {len(names)} objects] " + "; ".join(f"{k.lower()} {n}" for k, n in names[:150]) if names else ""
    if sx == ".proto":
        d = re.findall(r"(?m)^\s*(message|service|enum|rpc)\s+(\w+)", text); return f"[PROTO INDEX: {len(d)} definitions] " + "; ".join(f"{k} {n}" for k, n in d[:150]) if d else ""
    if sx in (".graphql", ".gql"):
        d = re.findall(r"(?m)^\s*(type|input|enum|interface|union|scalar|query|mutation|subscription)\s+(\w+)", text); return f"[GRAPHQL INDEX: {len(d)} definitions] " + "; ".join(f"{k} {n}" for k, n in d[:150]) if d else ""
    if sx in (".yaml", ".yml") and re.match(r"(?m)^\s*(openapi|swagger)\s*:", text):
        rows, path, in_paths = [], None, False
        for ln in text.split("\n"):
            if re.match(r"^\S", ln): in_paths = ln.startswith("paths:"); path = None; continue
            if not in_paths: continue
            m = re.match(r"^ {1,4}(/[^\s:]*):\s*$", ln) or re.match(r"^ {1,4}['\"](/[^'\"]*)['\"]:\s*$", ln)
            if m: path = m.group(1); continue
            m = re.match(r"^\s+(get|post|put|delete|patch|head|options):\s*$", ln)
            if m and path: rows.append(f"{m.group(1).upper()} {path}")
        return f"[API INDEX (yaml): {len(rows)} operations]\n" + "\n".join(rows[:400]) if rows else ""
    return ""

# ---------------------------------------------------------------- code repositories: a folder is read as ONE document
REPO_SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "env", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache", "dist", "build", "target",
                  ".next", ".nuxt", ".cache", "coverage", ".idea", ".vscode", "vendor", "site-packages", ".gradle", ".terraform"}
LOCK_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "cargo.lock", "gemfile.lock", "composer.lock", "go.sum", "uv.lock", "pipfile.lock", "bun.lockb"}
NAMED_TEXT = {"makefile", "dockerfile", "license", "readme", "procfile", "gemfile", "rakefile", "jenkinsfile", "codeowners", "authors", "changelog"}
SECRET_FILE = re.compile(r"(?i)(^\.env($|\.)|\.pem$|\.key$|\.p12$|\.pfx$|^id_rsa|^id_ed25519|\.keystore$|^credentials|^secrets?\.(json|ya?ml|txt|toml)$|^\.npmrc$|^\.pypirc$|\.kdbx$)")
SECRET_LINE = re.compile(r"(?i)(sk-ant-[A-Za-z0-9_-]{16,}|\bgh[pousr]_[A-Za-z0-9]{30,}|\bAKIA[0-9A-Z]{16}\b|\bxox[bp]-[A-Za-z0-9-]{10,}|\b\d{8,10}:AA[A-Za-z0-9_-]{30,}"
                         r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:api[_-]?key|secret|token|passwd|password|private[_-]?key)\w*\s*[:=]\s*['\"][^'\"\s]{16,}['\"]|\b0x[0-9a-fA-F]{64}\b)")
MANIFESTS = {"pyproject.toml", "setup.py", "setup.cfg", "package.json", "go.mod", "cargo.toml", "pom.xml", "build.gradle", "makefile", "dockerfile", "docker-compose.yml", "docker-compose.yaml", "requirements.txt", "gemfile", "composer.json"}
FILE_MAX = 1024 * 1024

def repo_files(root: pathlib.Path) -> list[str]:
    """Relative paths. Uses git's own ignore rules when the folder is a git repo; otherwise a walk with sane skips."""
    if (root / ".git").exists() and shutil.which("git"):
        r = subprocess.run(["git", "-C", str(root), "ls-files", "-co", "--exclude-standard", "-z"], capture_output=True)
        if r.returncode == 0: return sorted(x for x in r.stdout.decode("utf-8", "replace").split("\0") if x)
    out = []
    for dp, dn, fn in os.walk(root):
        dn[:] = sorted(d for d in dn if d not in REPO_SKIP_DIRS)
        out += [str(pathlib.Path(dp, f).relative_to(root)).replace(os.sep, "/") for f in fn]
    return sorted(out)

def _tier(rel: str) -> int:
    low = rel.lower(); base = low.rsplit("/", 1)[-1]
    if base.startswith(("readme", "contributing", "architecture", "claude.md", "agents.md", "design")): return 0
    if base in MANIFESTS or base.startswith("requirements"): return 1
    if "/test" in "/" + low or base.startswith("test_") or base.endswith(("_test.go", "_test.py")) or ".test." in base or ".spec." in base: return 5
    if low.startswith(("docs/", "doc/")) or base.endswith((".md", ".rst", ".txt")): return 2
    if base.endswith((".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".json", ".xml")): return 4
    return 3

def bundle_of(root: pathlib.Path) -> dict:
    """{'text','sha','elements','files'}: every readable text file in the folder, in order of importance, secrets left out."""
    root = root.resolve(); files = repo_files(root); read, skipped = [], collections.defaultdict(list); redacted = []; parts = []
    for rel in files:
        pth = root / rel; low = rel.lower(); base = low.rsplit("/", 1)[-1]; sx = pathlib.Path(base).suffix
        if any(seg in REPO_SKIP_DIRS for seg in rel.split("/")[:-1]): skipped["Dependency, build or cache folders"].append(rel); continue
        if not pth.is_file(): continue
        if SECRET_FILE.search(base): skipped["Secret-looking files (skipped on purpose)"].append(rel); continue
        if base in LOCK_FILES or base.endswith(".min.js") or base.endswith(".min.css") or base.endswith(".map"): skipped["Generated files (lock, minified, map)"].append(rel); continue
        if sx in IMAGE_EXTS: skipped["Images"].append(rel); continue
        if sx in AV_EXTS or sx in ARCHIVE_EXTS: skipped["Audio, video and archives"].append(rel); continue
        if sx in (".pdf", ".docx", ".pptx", ".odt", ".epub", ".xlsx", ".rtf"): skipped["Documents inside the repo (read each with rtplz)"].append(rel); continue
        if not (sx in TEXTY or sx in (".csv", ".tsv") or base in NAMED_TEXT or sx == ""): skipped["Other or binary files"].append(rel); continue
        try: size = pth.stat().st_size
        except OSError: continue
        if size > FILE_MAX: skipped["Files over 1 MB"].append(rel); continue
        data = pth.read_bytes()
        if b"\x00" in data[:4096]: skipped["Other or binary files"].append(rel); continue
        read.append((rel, data))
    read.sort(key=lambda x: (_tier(x[0]), x[0]))
    h = hashlib.sha256()
    for rel, data in sorted(read): h.update(rel.encode() + b"\0" + hashlib.sha256(data).digest())
    for k in sorted(skipped): h.update(k.encode() + b"\0" + "\0".join(sorted(skipped[k])).encode())
    for rel, data in read:
        txt = data.decode("utf-8", "replace").replace("\r\n", "\n"); lines = txt.split("\n"); out = []
        for i, ln in enumerate(lines, 1):
            if SECRET_LINE.search(ln): out.append(SECRET_LINE.sub("[REDACTED possible secret]", ln)); redacted.append(f"{rel}:{i}")
            else: out.append(ln)
        parts.append(f"=== {rel} ({len(lines)} lines) ===\n" + "\n".join(out).strip("\n"))
    nwords = sum(ulen(x) for x in parts)
    head = [f"[REPOSITORY {root.name}: {len(read)} files read, {nwords:,} words]", "files in reading order:"] + [f"  {rel}" for rel, _ in read[:600]] + ([f"  ... +{len(read) - 600} more"] if len(read) > 600 else [])
    if skipped: head += ["not read:"] + [f"  {k}: {len(v)}" for k, v in sorted(skipped.items())]
    if redacted: head += [f"possible secrets redacted from the text below: {len(redacted)} (values never shown)"]
    els = []; n = 0
    for k, v in sorted(skipped.items()):
        n += 1; els.append({"id": f"S{n:02d}", "kind": "figure" if k == "Images" else "skipped", "label": f"{k} x{len(v)}", "page": 0, "no_render": True, "why": "skipped on purpose; first items: " + ", ".join(v[:5])})
    if redacted: n += 1; els.append({"id": f"S{n:02d}", "kind": "skipped", "label": f"Possible secrets redacted x{len(redacted)}", "page": 0, "no_render": True, "why": "values removed so they never reach the agent; at " + ", ".join(redacted[:8])})
    return {"text": "\n".join(head) + "\n\n" + "\n\n".join(parts), "sha": h.hexdigest(), "elements": els, "files": len(read)}

_BUNDLE_CACHE: dict = {}
def bundle_cached(root: pathlib.Path) -> dict:
    k = str(root.resolve())
    if k not in _BUNDLE_CACHE: _BUNDLE_CACHE[k] = bundle_of(root)
    return _BUNDLE_CACHE[k]

_DOC_CACHE: dict = {}
def doc_of(p: pathlib.Path) -> dict:
    k = (str(p.resolve()), p.stat().st_mtime_ns)
    if k not in _DOC_CACHE: _DOC_CACHE[k] = read_document(p)
    return _DOC_CACHE[k]

_EMAIL_CACHE: dict = {}
def email_of(p: pathlib.Path) -> dict:
    k = (str(p.resolve()), p.stat().st_mtime_ns)
    if k not in _EMAIL_CACHE: _EMAIL_CACHE[k] = read_email(p)
    return _EMAIL_CACHE[k]

def doc_elements(p: pathlib.Path) -> list[dict]:
    n = len(doc_of(p)["images"])
    return [{"id": "F01", "kind": "figure", "label": f"Images x{n}" if p.suffix.lower() != ".xlsx" else f"Charts/images x{n}", "page": 0, "no_render": True}] if n else []

MIME_EXT = {"application/pdf": ".pdf", "text/html": ".html", "application/xhtml+xml": ".html", "text/plain": ".txt", "text/markdown": ".md",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
            "application/vnd.openxmlformats-officedocument.presentationml.presentation": ".pptx",
            "application/vnd.oasis.opendocument.text": ".odt", "application/epub+zip": ".epub", "application/rtf": ".rtf", "text/rtf": ".rtf", "text/csv": ".csv", "text/tab-separated-values": ".tsv",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx"}
URL_MAX = 60 * 1024 * 1024

def is_url(s: str) -> bool: return bool(re.match(r"(?i)^[a-z][a-z0-9+.-]*://", s))

HOST_DELAY = {"arxiv.org": 15.0}          # seconds between requests. arXiv's robots.txt asks for a 15 s crawl delay.

def polite_wait(host: str, state_dir: pathlib.Path, now=None, sleep=None) -> float:
    """Wait so that requests to the same host stay apart, across separate rtplz runs. Returns seconds slept."""
    import time
    now = now or time.time; sleep = sleep or time.sleep
    key, gap = next(((k, v) for k, v in HOST_DELAY.items() if host == k or host.endswith("." + k)), (None, 0.0))
    if not gap: return 0.0
    state_dir.mkdir(parents=True, exist_ok=True); f = state_dir / f".last-{safe_name(key)}"      # one timer per DOMAIN, not per subdomain
    try: last = float(f.read_text())
    except (OSError, ValueError): last = 0.0
    wait = max(0.0, last + gap - now())
    if wait: sleep(wait)
    f.write_text(str(now())); return wait

def fetch_url(url: str) -> pathlib.Path:
    """Download a web page or document into the cache and return the local file. http and https only."""
    u = urllib.parse.urlparse(url)
    if u.scheme.lower() not in ("http", "https") or not u.netloc: sys.exit(f"REFUSE: only http and https addresses are read, not '{u.scheme or url}'.")
    polite_wait(u.netloc.lower().split(":")[0], CACHE / "_web")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": f"readthisplz/{__version__} (reading a page for its user)"}), timeout=60) as r:
            data = r.read(URL_MAX + 1); ctype = r.headers.get_content_type(); final = r.geturl()
    except urllib.error.HTTPError as e: sys.exit(f"REFUSE: the server answered HTTP {e.code} for {url}")
    except Exception as e: sys.exit(f"REFUSE: could not fetch {url} ({type(e).__name__})")
    if len(data) > URL_MAX: sys.exit(f"REFUSE: {url} is over {URL_MAX // 2**20} MB.")
    ext = MIME_EXT.get(ctype) or pathlib.PurePosixPath(urllib.parse.urlparse(final).path).suffix.lower()
    if ext not in EXTS: sys.exit(f"REFUSE: content type '{ctype}' is not a readable document.")
    d = CACHE / "_web"; d.mkdir(parents=True, exist_ok=True)
    name = safe_name(pathlib.PurePosixPath(urllib.parse.urlparse(final).path).stem or u.netloc)[:60]
    dest = d / f"{hashlib.sha256(data).hexdigest()[:12]}_{name}{ext}"
    dest.write_bytes(data); wtext(dest.with_suffix(dest.suffix + ".url"), final)
    return dest

def url_of(p: pathlib.Path) -> str:
    f = p.with_suffix(p.suffix + ".url")
    return rtext(f).strip() if f.exists() else ""

def find_file(arg: str, allow_dir: bool = False) -> pathlib.Path:
    """'name', 'name.pdf' or a path. No extension needed. One match -> use it. Many -> refuse and list."""
    if is_url(arg): return fetch_url(arg)
    p = pathlib.Path(arg).expanduser()
    if allow_dir and p.is_dir(): return p
    if p.is_file(): refuse_if_not_readable(p); return p
    if p.exists() and not p.is_dir(): sys.exit(f"REFUSE: {arg} is not a regular file (a pipe, device or socket). Give a real file")     # no fallback to another name
    for e in sorted(EXTS):
        if p.with_name(p.name + e).is_file(): return p.with_name(p.name + e)
    want = p.name.lower(); stem = pathlib.Path(want).stem if pathlib.Path(want).suffix in EXTS else want
    tiers = [[pathlib.Path.cwd()], [pathlib.Path(r).expanduser() for r in SEARCH_ROOTS]]   # nearest first
    for roots in tiers:
        exact, loose = [], []
        for root in roots:
            if not root.is_dir(): continue
            base = len(root.parts)
            for dp, dn, fn in os.walk(root):
                dn[:] = [d for d in dn if d not in SKIP_DIRS and len(pathlib.Path(dp).parts) - base < 4
                         and pathlib.Path(dp, d).resolve() != CACHE.resolve()]
                for f in fn:
                    fp = pathlib.Path(dp, f)
                    if fp.suffix.lower() not in EXTS: continue
                    if fp.stem.lower() == stem: exact.append(fp.resolve())
                    elif stem in fp.stem.lower(): loose.append(fp.resolve())
        hits = list(dict.fromkeys(exact)) or list(dict.fromkeys(loose))
        if len(hits) == 1: return hits[0]
        if hits: sys.exit(f"REFUSE: {len(hits)} files match '{arg}'. Ask the user which one:\n" + "\n".join(f"  {h}" for h in hits[:10]))
    sys.exit(f"REFUSE: no file matching '{arg}' in the current folder, Downloads, Documents or Desktop. Give a path.")

def sha_of(p: pathlib.Path) -> str: return bundle_cached(p)["sha"] if p.is_dir() else hashlib.sha256(p.read_bytes()).hexdigest()

def resolve(arg: str) -> str:
    """A work dir path, or a hash prefix of a cache entry."""
    p = pathlib.Path(arg)
    hits = [d for d in CACHE.glob(arg + "*") if (d / "ledger.json").exists()] if CACHE.is_dir() and re.fullmatch(r"[0-9a-f]{6,64}", arg) else []
    if len(hits) == 1: return str(hits[0])                                              # a hash means the CACHE: a folder of that name in the current directory must not win
    if (p / "ledger.json").exists(): return str(p)
    hits = [d for d in CACHE.glob(arg + "*") if (d / "ledger.json").exists()] if CACHE.is_dir() else []
    if len(hits) == 1: return str(hits[0])
    sys.exit(f"REFUSE: '{arg}' is not a work dir, and matches {len(hits)} cache entries")

VER_TEXT = re.compile(r"(?i)\b(version\s+\d+(?:\.\d+)*|v\d+\.\d+(?:\.\d+)*|revised|supersed\w*|draft|preprint|working paper|manuscript)\b")
VER = re.compile(r"(?i)\b(v\d+(?:\.\d+)*|version[ _-]?\d+(?:\.\d+)*|rev(?:ision)?[ _-]?\d+|draft|final|manuscript|preprint|revised|supersed\w*)\b")
DATE = re.compile(r"\b(\d{4}[-_.]\d{2}[-_.]\d{2}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? \d{1,2},? \d{4}|\d{1,2} (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* \d{4})\b")
IDS = re.compile(r"(?i)(arXiv:\s*\d{4}\.\d{4,5}(?:v\d+)?|SSRN[^\n]{0,30}?\d{6,8}|10\.\d{4,9}/[^\s)\]]+)")

BANNER = re.compile(r"(?i)^\s*(?:published|accepted|appeared|to appear|preprint|under review|submitted|proceedings|conference paper|copyright|©|working paper|draft|technical report|arxiv:)\b|published as a conference paper")

def title_of(path: pathlib.Path, text: str) -> str:
    if path.is_dir(): return path.resolve().name
    if path.suffix.lower() in OFFICE and len(doc_of(path)["title"].split()) >= 2: return doc_of(path)["title"][:120]
    if path.suffix.lower() in (".html", ".htm"):
        t = html_to_text(rtext(path))[0]
        if len(t.split()) >= 2: return t[:120]
    if path.suffix.lower() == ".pdf":
        t = re.search(r"Title:\s+(.+)", run(["pdfinfo", str(path)]).stdout)
        if t and len(t.group(1).split()) >= 3 and not BANNER.search(t.group(1)): return norm(t.group(1))       # a metadata title that is a venue banner is no title
    for ln in text.splitlines()[:25]:
        if len(ln.split()) >= 3 and not re.match(r"(?i)\s*(abstract|page|\d)", ln) and not BANNER.search(ln): return norm(ln)[:120]
    return path.stem

def title_key(t: str) -> str: return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", t).lower())[:8])

def hints(path: pathlib.Path, text: str) -> dict:
    """Version evidence, each with WHERE it was found. Evidence only; the reader decides."""
    where = {"filename": path.stem, "folder": "/".join(path.resolve().parts[-3:-1]),
             "text-start": text[:4000], "text-end": text[-2000:]}
    if path.suffix.lower() in (".html", ".htm"):
        where.pop("text-end")          # a web page ends with 'related posts': their dates are not this page's version
        where["text-start"] = text[:1200]   # the page's own 'Published <date>' sits at the very top
    h = {"versions": [], "dates": [], "ids": []}
    for loc, src in where.items():
        src = src.replace("_", " ")                            # \b does not split on '_', so 'w_v1.2' would be missed
        rx = VER_TEXT if loc.startswith("text") else VER      # bare 'V3' in text means Uniswap V3, not a paper version
        h["versions"] += [f"{m} [{loc}]" for m in dict.fromkeys(rx.findall(src))]
        h["dates"] += [f"{m} [{loc}]" for m in dict.fromkeys(DATE.findall(src))]
        if loc.startswith("text"): h["ids"] += [norm(m) + f" [{loc}]" for m in dict.fromkeys(IDS.findall(src))]
    if path.suffix.lower() in (".html", ".htm"):      # a labelled date ('Published Aug 1, 2025') beats any other date near the top
        lab = re.search(r"(?i)\b(published|posted|updated|date)\b\s*:?\s*(" + DATE.pattern.strip(r"\b") + ")", text[:1200])
        if lab: h["dates"] = [f"{lab.group(2)} ({lab.group(1).lower()}) [text-start]"]
    if path.suffix.lower() in OFFICE:
        for k, v in doc_of(path)["meta"].items():
            if k in ("modified", "created", "revision", "date", "creation-date", "version"): h["dates" if "date" in k or k in ("modified", "created") else "versions"].append(f"{v} ({k}) [metadata]")
    u = url_of(path)
    if u:
        h["ids"].append(f"{u} [url]"); h["versions"] += [f"{m} [url]" for m in dict.fromkeys(VER.findall(u.replace("_", " ")))]
    h["mtime"] = int(path.stat().st_mtime)
    return h

def entry_meta(d: pathlib.Path):
    try: return json.loads(rtext(d / "meta.json")), json.loads(rtext(d / "ledger.json"))
    except (OSError, ValueError): return None, None

def coverage(led) -> tuple[int, int]: return sum(1 for c in led["chunks"] if c["quote"]), len(led["chunks"])

def siblings(key: str, sha: str):
    out = []
    for d in CACHE.glob("*") if CACHE.is_dir() else []:
        m, led = entry_meta(d)
        if m and m["title_key"] == key and m["sha256"] != sha: out.append((d.name, m, led))
    return out

def describe(m: dict) -> str:
    bits = (m["hints"]["versions"][:3] + m["hints"]["dates"][:2] + m["hints"]["ids"][:1]) or ["no version text found"]
    return "; ".join(bits)

def cmd_check(a):
    f = find_file(a.file, allow_dir=True); sha = sha_of(f); text = load_text(f); t = title_of(f, text); key = title_key(t)
    d = CACHE / sha[:16]; m, led = entry_meta(d)
    print(f"title: {t}\nversion evidence: {describe({'hints': hints(f, text)})}")
    if led:
        c, n = coverage(led)
        print(f"{'CACHED-COMPLETE' if c == n else 'CACHED-PARTIAL'} {c}/{n} chunks. Hash {sha[:16]} unchanged. " +
              ("Use recall. Do not re-read." if c == n else "Resume with: next " + sha[:16]))
    else:
        print(f"NEW. Hash {sha[:16]} is not in the cache. Run: extract \"{f}\"")
    for name, m2, led2 in siblings(key, sha):
        c, n = coverage(led2)
        print(f"SAME-TITLE, DIFFERENT BYTES: {name} ({m2['source']}) {c}/{n} read; evidence: {describe(m2)}")

def cmd_scan(a):
    root = pathlib.Path(a.folder); groups = collections.defaultdict(list)
    repos = sorted({g.parent for g in root.rglob(".git")}) if root.is_dir() else []
    files = [p for p in sorted(root.rglob("*")) if p.is_file() and p.suffix.lower() in SCAN_EXTS and ".git" not in p.parts
             and CACHE.resolve() not in p.resolve().parents and not any(r in p.parents for r in repos)]
    for r in repos: print(f"[REPO ] {r.relative_to(root) if r != root else '.'}  | read it as one unit: rtplz extract <folder>")
    for p in files[: a.max]:
        text = load_text(p); sha = sha_of(p); t = title_of(p, text)
        m, led = entry_meta(CACHE / sha[:16])
        st = "NEW" if not led else ("CACHED" if coverage(led)[0] == coverage(led)[1] else "PARTIAL")
        groups[title_key(t)].append((p, sha, t, st, hints(p, text)))
    for key, items in groups.items():
        print(f"\n# {items[0][2]}" + (f"   <-- {len(set(i[1] for i in items))} DIFFERENT VERSIONS" if len({i[1] for i in items}) > 1 else ""))
        for p, sha, t, st, h in items:
            print(f"  [{st:7}] {sha[:8]}  {p.relative_to(root)}  | {describe({'hints': h})}")
    print(f"\n{len(files)} files, {len(groups)} papers, {sum(1 for g in groups.values() for i in g if i[3] == 'NEW')} new")
    print("Newest is NOT guessed. Compare the version evidence above, then choose.")

def cmd_list(a):
    for d in sorted(CACHE.glob("*")) if CACHE.is_dir() else []:
        m, led = entry_meta(d)
        if m: c, n = coverage(led); print(f"{d.name}  {c}/{n}  {m['title'][:60]}  | {describe(m)}")

def cmd_recall(a):
    terms = [t.lower() for t in a.query]; res = []
    for d in CACHE.glob("*") if CACHE.is_dir() else []:
        m, led = entry_meta(d)
        if not m: continue
        for c in led["chunks"]:
            if not c["quote"]: continue
            body = (c["gist"] + " " + c["quote"] + " " + chunk_text(d, c["id"])).lower()
            score = sum(body.count(t) for t in terms)
            if all(t in body for t in terms): res.append((score, d.name, m, c))
    for score, name, m, c in sorted(res, key=lambda r: -r[0])[: a.n]:
        print(f"[{name} {c['id']}] {m['title'][:50]} | {describe(m)}\n  gist: {c['gist']}\n  quote: \"{c['quote']}\"")
    if not res: print("NO MATCH in read chunks. Absence here is not absence in the paper: unread papers are not searched.")


TAB_RX = re.compile(r"(?m)^Table\s+(\d+|[IVX]+)[.:]")
FIG_RX = re.compile(r"(?m)^(?:Figure|Fig\.)\s*(\d+)[.:]")
MATH_RX = re.compile(r"[∑∫√≤≥≠∈∂∇⇒∀∃∝α-ωΔΣΩ]|^\s*\(\d{1,2}\)\s*$|=.*\(\d{1,2}\)\s*$")

MATH_ALNUM = re.compile("[\U0001D400-\U0001D7FF]")      # math italic letters PDFs use for variables

def is_math_line(ln: str) -> bool:
    """Display equations stand alone on a short line. Long prose lines with an inline symbol do not count."""
    ln = ln.strip()
    return 0 < len(ln) <= 70 and (bool(MATH_RX.search(ln)) or len(MATH_ALNUM.findall(ln)) >= 2)
MATH_LINES_PER_PAGE = 3        # heuristic: a page with this many math-looking lines counts as an equation page

def pdf_pages(path: pathlib.Path) -> list[str]:
    return run(["pdftotext", str(path), "-"]).stdout.split("\f")

INK_PCT = float(os.environ.get("RR_INK_PCT", "2.0"))   # % of a page's area that is ink NOT under text
MATH_FONT = re.compile(r"(?i)(CMMI|CMSY|CMEX|MSAM|MSBM|txsys|txmi|math|STIX|Symbol|euex|rsfs|eufm)")

def anchor_tok(t: str) -> str: return re.sub(r"[^\w.\-]", "", unicodedata.normalize("NFKC", t).lower()).strip(".-")

def layout_data(path: pathlib.Path) -> list[dict]:
    """Per page: size, every word box, and ANCHORS = tokens from short, small-type lines (axis labels, chart values)."""
    import html as _h
    x = run(["pdftotext", "-bbox-layout", str(path), "-"]).stdout
    out = []
    for pg in re.split(r"<page ", x)[1:]:
        w, h = map(float, re.search(r'width="([\d.]+)" height="([\d.]+)"', pg).groups()); words, lines = [], []
        for ln in re.findall(r"<line [^>]*>(.*?)</line>", pg, re.S):
            lw = [(float(a), float(b), float(c), float(d), _h.unescape(t)) for a, b, c, d, t in
                  re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>', ln)]
            words += lw; lines.append(lw)
        med = sorted(q[3] - q[1] for q in words)[len(words) // 2] if words else 0
        boxes = [(min(q[0] for q in lw), min(q[1] for q in lw), max(q[2] for q in lw), max(q[3] for q in lw), " ".join(q[4] for q in lw), len(lw)) for lw in lines if lw]
        anchors = set()
        for lw in lines:
            if 0 < len(lw) <= 4 and all((q[3] - q[1]) < 0.9 * med for q in lw):
                for q in lw:
                    t = anchor_tok(q[4])
                    if len(t) >= 2 and (any(ch.isdigit() for ch in t) or len(t) >= 4): anchors.add(t)
        out.append({"w": w, "h": h, "words": words, "anchors": sorted(anchors), "lines": boxes, "med": med})
    return out

def ink_outside_text(path: pathlib.Path, pg: int, ld: dict, dpi: int = 50) -> float:
    """Percent of the page body that is dark pixels not covered by any text box: drawings, charts, rules."""
    import tempfile
    try: from PIL import Image
    except ImportError: return -1.0            # caller reports it; text extraction must not depend on Pillow
    base = pathlib.Path(tempfile.mkdtemp()) / "p"
    run(["pdftoppm", "-r", str(dpi), "-gray", "-png", "-singlefile", "-f", str(pg), "-l", str(pg), str(path), str(base)])
    try: im = Image.open(str(base) + ".png").convert("L")
    except OSError: return 0.0
    W, H = im.size; sx, sy = W / ld["w"], H / ld["h"]; px = im.load(); mask = bytearray(W * H)
    for x0, y0, x1, y1, _ in ld["words"]:
        for yy in range(max(int(y0 * sy) - 1, 0), min(int(y1 * sy) + 2, H)):
            for xx in range(max(int(x0 * sx) - 1, 0), min(int(x1 * sx) + 2, W)): mask[yy * W + xx] = 1
    tot = dark = 0
    for yy in range(int(0.06 * H), int(0.94 * H)):
        for xx in range(int(0.06 * W), int(0.94 * W)):
            tot += 1
            if px[xx, yy] < 200 and not mask[yy * W + xx]: dark += 1
    return 100.0 * dark / max(tot, 1)

def page_has_math_font(path: pathlib.Path, pg: int) -> bool:
    f = run(["pdffonts", "-f", str(pg), "-l", str(pg), str(path)]).stdout
    return any(MATH_FONT.search(l.split()[0]) for l in f.splitlines()[2:] if l.split())

INV_WARN: set = set()
INV_LD: dict = {}

def inventory(path: pathlib.Path) -> list[dict]:
    """Every table, figure, uncaptioned drawing and equation page. HEURISTICS: they can miss or over-flag."""
    els, seen = [], set(); pages = pdf_pages(path); ld = layout_data(path); INV_LD[str(path.resolve())] = ld
    for pg, text in enumerate(pages, 1):
        if not text.strip() or pg > len(ld): continue
        got_fig = False
        for m in TAB_RX.finditer(text):
            lab = f"Table {m.group(1)}"
            if lab not in seen: seen.add(lab); els.append({"kind": "table", "label": lab, "page": pg})
        for m in FIG_RX.finditer(text):
            lab = f"Fig {m.group(1)}"
            if lab not in seen: seen.add(lab); got_fig = True; els.append({"kind": "figure", "label": lab, "page": pg, "anchors_raw": ld[pg - 1]["anchors"]})
        ink = ink_outside_text(path, pg, ld[pg - 1])
        if ink < 0: INV_WARN.add("Pillow not installed: detection of uncaptioned drawings was SKIPPED (pip install pillow).")
        if not got_fig and ink >= INK_PCT:
            els.append({"kind": "figure", "label": f"Visual p{pg}", "page": pg, "uncaptioned": True, "anchors_raw": ld[pg - 1]["anchors"]})
        math_lines = sum(1 for ln in text.splitlines() if is_math_line(ln))
        eqnum = any(re.fullmatch(r"\(\d{1,2}\)", ln.strip()) for ln in text.splitlines())     # a lone "(4)" is an equation number
        if math_lines >= MATH_LINES_PER_PAGE or eqnum or (math_lines >= 2 and page_has_math_font(path, pg)):
            els.append({"kind": "equation", "label": f"Eq p{pg}", "page": pg})
    pref = {"table": "T", "figure": "F", "equation": "E"}; n = collections.Counter()
    for e in els: n[e["kind"]] += 1; e["id"] = f"{pref[e['kind']]}{n[e['kind']]:02d}"
    return els

NEEDS = {"skipped": "a separate decision (skipped on purpose: the reference list, secrets, generated or binary files, other documents)", "figure": "an image-viewing tool (vision model)", "equation": "an image-viewing tool, or a math OCR tool",
         "table": "an image-viewing tool (optional: confirms row/column alignment)"}


def crop_text(path: pathlib.Path, pg: int, box, limit: int = 6000) -> str:
    """Layout-mode text of one rectangle of one page. Keeps rows and columns aligned (axis ticks, heatmap cells, stacked sub/superscripts)."""
    x0, y0, x1, y1 = (int(v) for v in box)
    r = run(["pdftotext", "-layout", "-f", str(pg), "-l", str(pg), "-x", str(max(x0, 0)), "-y", str(max(y0, 0)), "-W", str(max(x1 - x0, 1)), "-H", str(max(y1 - y0, 1)), str(path), "-"])
    out = [re.sub(r"[ \t]{5,}", "    ", ln.rstrip()) for ln in r.stdout.splitlines() if ln.strip()]
    return "\n".join(out)[:limit]

def _merge_boxes(boxes, gap):
    """Union boxes that overlap once each is grown by gap points."""
    boxes = [list(b) for b in boxes]; changed = True
    while changed:
        changed = False
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                a, b = boxes[i], boxes[j]
                if a[0] - gap <= b[2] and b[0] - gap <= a[2] and a[1] - gap <= b[3] and b[1] - gap <= a[3]:
                    boxes[i] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]; boxes.pop(j); changed = True; break
            if changed: break
    return boxes

def figure_text_chunks(path: pathlib.Path, els: list[dict]) -> list[str]:
    """For each figure: the text printed INSIDE it (axis labels, tick values, legends, data labels), read from the PDF's own text layer.
    Heuristic: small-type short lines on a page, merged into regions, handed to the nearest caption. A raster image has no such text."""
    ld = INV_LD.get(str(path.resolve())) or layout_data(path); out = []
    for pg in sorted({e["page"] for e in els if e["kind"] == "figure"}):
        L = ld[pg - 1]; med = L["med"] or 1
        figlines = [b for b in L["lines"] if 0 < b[5] <= 4 and (b[3] - b[1]) < 0.9 * med and not re.match(r"(?i)^(figure|fig\.|table)\s*\d", b[4])]
        regions = [r for r in _merge_boxes([b[:4] for b in figlines], max(10, med * 1.6)) if sum(1 for b in figlines if r[0] - 1 <= b[0] and b[2] <= r[2] + 1 and r[1] - 1 <= b[1] and b[3] <= r[3] + 1) >= 5]
        caps = [(b[1], b[0], b[2], e) for e in els if e["kind"] == "figure" and e["page"] == pg for b in L["lines"] if re.match(rf"(?i)^(figure|fig\.)\s*{re.escape(e['label'].split()[-1])}\b", b[4])]
        mine = {e["id"]: [] for e in els if e["kind"] == "figure" and e["page"] == pg}
        for r in sorted(regions, key=lambda r: (r[1], r[0])):
            cx = (r[0] + r[2]) / 2; same_col = [c4 for c4 in caps if c4[1] - 30 <= cx <= c4[2] + 30] or caps          # side-by-side figures: match the caption's column first
            below = sorted((cy - r[3], e["id"]) for cy, x0, x1, e in same_col if cy >= r[3] - 2); above = sorted((r[1] - cy, e["id"]) for cy, x0, x1, e in same_col if cy < r[3] - 2)
            owner = (below or above or [(0, next(iter(mine), None))])[0][1]
            if owner: mine[owner].append(r)
        for e in els:
            if e["kind"] != "figure" or e["page"] != pg: continue
            texts = [t for t in (crop_text(path, pg, (r[0] - 4, r[1] - 3, r[2] + 6, r[3] + 3)) for r in mine.get(e["id"], [])) if len(t.split()) >= 4]
            if texts:
                out.append(f"[FIGURE TEXT {e['label']}, page {pg}: only the text printed inside the figure (axis labels, tick values, legends, data labels), read from the PDF text layer. "
                           f"The picture, shapes and trends are NOT in this text.]\n" + "\n--\n".join(texts))
                e["chunk"] = f"f{len(out):03d}"
    return out

def equation_text_chunks(path: pathlib.Path, els: list[dict]) -> list[str]:
    """For each equation page: the math lines and the lines around them, cropped to their own column, in layout mode (stacked fractions, subscripts and constraints stay on their own lines)."""
    ld = INV_LD.get(str(path.resolve())) or layout_data(path); out = []
    for e in els:
        if e["kind"] != "equation": continue
        L = ld[e["page"] - 1]; lh = max(L["med"], 6) * 1.25; pw = L["w"]
        ismath = lambda b: is_math_line(b[4]) or len(MATH_ALNUM.findall(b[4])) >= 2 or re.fullmatch(r"\(\d{1,2}\)", b[4].strip()) is not None
        mb = [b for b in L["lines"] if ismath(b)]
        if not mb: continue
        regions = []
        for b in mb:
            col = (0, pw) if (b[2] - b[0]) > pw * 0.6 or (b[0] < pw * 0.45 and b[2] > pw * 0.55) else ((0, pw / 2 + 4) if (b[0] + b[2]) / 2 < pw / 2 else (pw / 2 - 4, pw))
            regions.append([col[0], b[1] - lh * 1.2, col[1], b[3] + lh * 1.2])
        blocks = _merge_boxes(regions, 2); texts = [t for t in (crop_text(path, e["page"], r) for r in sorted(blocks, key=lambda r: (r[0] > pw / 2, r[1]))) if t.strip()]
        if texts:
            out.append(f"[EQUATION TEXT page {e['page']}: the math lines and the lines around them, cropped to their column, in layout mode. "
                       f"Symbols, signs and fractions can still be wrong or missing. Check against a page image before relying on a formula.]\n" + "\n--\n".join(texts))
            e["chunk"] = f"q{len(out):03d}"
    return out

def table_column(L: dict, label: str):
    """x-range of the column that holds the table caption: the full page, or one half of it."""
    num = re.escape(label.split()[-1]); pw = L["w"]
    cap = next((b for b in sorted(L["lines"], key=lambda b: (b[1], b[0])) if re.match(rf"(?i)^table\s*{num}\b", b[4])), None)
    if not cap: return None
    if (cap[2] - cap[0]) > pw * 0.55 or (cap[0] < pw * 0.4 and cap[2] > pw * 0.6): return (0, pw)
    return (0, pw / 2 + 4) if (cap[0] + cap[2]) / 2 < pw / 2 else (pw / 2 - 4, pw)

def table_slice(text: str, label: str):
    """From the caption line down to the end of the table. The end is a gap of 2+ blank lines FOLLOWED BY a prose line (8+ words, single spaces).
    A table with blank lines inside it therefore keeps going. None if the caption is not found."""
    lines = text.splitlines(); num = re.escape(label.split()[-1])
    start = next((i for i, ln in enumerate(lines) if re.match(rf"(?i)^\s*table\s*{num}\b", ln)), None)
    if start is None: return None
    end, blanks = len(lines), 0
    for i in range(start + 1, len(lines)):
        ln = lines[i]
        if not ln.strip(): blanks += 1; continue
        if re.match(r"(?i)^\s*(table|figure|fig\.)\s*\d", ln): end = i; break
        if blanks >= 2 and len(ln.split()) >= 8 and not re.search(r"\S {3,}\S", ln.strip()): end = i; break
        blanks = 0
    top = start
    if sum(1 for ln in lines[start + 1:end] if ln.strip()) < 3:         # caption BELOW its table: the rows are above the caption
        blanks = 0
        for i in range(start - 1, -1, -1):
            ln = lines[i]
            if not ln.strip(): blanks += 1; continue
            if re.match(r"(?i)^\s*(table|figure|fig\.)\s*\d", ln): break
            if blanks >= 2 and len(ln.split()) >= 8 and not re.search(r"\S {3,}\S", ln.strip()): break
            blanks = 0; top = i
    return "\n".join(lines[top:end]).rstrip()

def table_chunks(path: pathlib.Path, els: list[dict], full_pages: bool = False) -> list[str]:
    """One layout-mode chunk per table, cropped to its own region (caption plus rows). No clear region: the whole page, so nothing is lost."""
    out = []; ld = None
    for pg in sorted({e["page"] for e in els if e["kind"] == "table"}):
        mine = [e for e in els if e["kind"] == "table" and e["page"] == pg]; pieces = []
        if not full_pages:
            ld = ld or (INV_LD.get(str(path.resolve())) or layout_data(path))
            for e in mine:
                col = table_column(ld[pg - 1], e["label"]); t = ""
                if col:
                    x0, x1 = int(col[0]), int(col[1]); H = int(ld[pg - 1]["h"])
                    raw = run(["pdftotext", "-layout", "-f", str(pg), "-l", str(pg), "-x", str(x0), "-y", "0", "-W", str(max(x1 - x0, 1)), "-H", str(H), str(path), "-"]).stdout
                    t = table_slice(raw, e["label"]) or ""
                if len(t.split()) >= 12: pieces.append(([e], f"[TABLE {e['label']}, page {pg}: cut from the page at the caption to the end of the table. Layout extraction keeps rows and columns aligned.]\n{t}"))
                else: pieces = []; break
        if not pieces:
            t = run(["pdftotext", "-layout", "-f", str(pg), "-l", str(pg), str(path), "-"]).stdout
            if len(t.split()) >= 20: pieces = [(mine, f"[TABLE PAGE {pg}: {', '.join(e['label'] for e in mine)}. Layout extraction keeps rows and columns aligned.]\n{t}")]
        for es, text in pieces:
            out.append(text)
            for e in es: e["chunk"] = f"t{len(out):03d}"
    return out

def render_pages(outdir, d, src: str):
    """PNG per figure/equation page with an unguessable code stamped on it. Reading the code proves the image was opened."""
    try: from PIL import Image, ImageDraw, ImageFont
    except ImportError: sys.exit("REFUSE: Pillow is needed to render page images. Run: pip install pillow")
    fdir = pathlib.Path(outdir) / "figures"; fdir.mkdir(exist_ok=True)
    d.setdefault("salt", secrets.token_hex(8)); d.setdefault("codes", {})
    for pg in sorted({e["page"] for e in d["elements"] if not e.get("no_render")}):
        base = fdir / f"p{pg:02d}"
        if (base.with_suffix(".png")).exists() and str(pg) in d["codes"]: continue
        run(["pdftoppm", "-r", "110", "-png", "-singlefile", "-f", str(pg), "-l", str(pg), src, str(base)])
        code = secrets.token_hex(2); im = Image.open(base.with_suffix(".png")).convert("RGB"); dr = ImageDraw.Draw(im)
        dr.rectangle([0, 0, im.width, 56], fill="white"); dr.text((12, 6), f"VIEW CODE: {code}", fill="black", font=ImageFont.load_default(size=40))
        im.save(base.with_suffix(".png")); d["codes"][str(pg)] = hashlib.sha256((d["salt"] + code).encode()).hexdigest()

def element_status(outdir, d, e) -> str:
    if e["kind"] in ("figure", "equation") and e.get("chunk") and not e.get("viewed"):
        c = next((c for c in d["chunks"] if c["id"] == e["chunk"]), None)
        if c and c["quote"]:
            return ("read as text (chunk " + c["id"] + "): labels and values only, not the picture" if e["kind"] == "figure"
                    else "read as text (chunk " + c["id"] + "): layout mode, symbols may be wrong")
        return "NOT READ (text chunk " + e["chunk"] + " pending)"
    if e["kind"] == "table":
        c = next((c for c in d["chunks"] if c["id"] == e.get("chunk")), None)
        if c and c["quote"]: return "read (layout chunk " + c["id"] + ")" + (", viewed" if e.get("viewed") else "")
        return "NOT READ (table chunk " + (e.get("chunk") or "skipped by --tables skip") + ")"
    if e.get("viewed"): return "viewed"
    if e.get("no_render"): return "NOT READ (" + e.get("why", "embedded images are not rendered for this file type: open the file itself to see them") + ")"
    img = pathlib.Path(outdir) / "figures" / f"p{e['page']:02d}.png"
    return f"NOT READ (image ready: {img}; view it, then run view)" if img.exists() else "NOT READ (not rendered; run render)"

def unread(outdir, d): return [e for e in d.get("elements", []) if element_status(outdir, d, e).startswith("NOT READ")]

def print_elements(outdir, d, limit=12):
    els = d.get("elements", [])
    if not els: return
    k = collections.Counter(e["kind"] for e in els); u = unread(outdir, d); un = collections.Counter(e["kind"] for e in u)
    print("elements: " + " | ".join(f"{'skipped items' if kind == 'skipped' else kind + 's'} {k[kind]} (NOT READ {un[kind]})" for kind in ("table", "figure", "equation", "skipped") if k[kind]))
    rows = [e for e in u if "pending" not in element_status(outdir, d, e) and (e["kind"] != "table" or "skipped" in element_status(outdir, d, e))]     # pending chunks are just unread chunks
    for e in rows[:limit]: print(f"  NOT READ {e['id']} {e['label']}{' p' + str(e['page']) if e['page'] else ''}: {element_status(outdir, d, e)[:110]}")
    if len(rows) > limit: print(f"  ... +{len(rows) - limit} more NOT READ: " + ", ".join(e["label"] for e in rows[limit:])[:400] + ". Name every one under 'Not read:' in the notes.")
    if any(e["kind"] == "equation" for e in els): print("  note: equations lose symbols, signs and fractions in text. Treat equation text as UNVERIFIED until viewed.")

def limits_text(outdir, d) -> str:
    els = d.get("elements", []); u = unread(outdir, d); out = []
    if not els: return ""
    by = collections.defaultdict(list)
    for e in u:
        st = element_status(outdir, d, e)
        if "pending" in st or (e["kind"] == "table" and "skipped" not in st): continue     # pending chunk = just unread text, not a tool gap
        by[NEEDS[e["kind"]]].append(e)
    for need, es in by.items():
        out.append(f"- {len(es)} item(s) need {need}: " + ", ".join(f"{e['label']}" + (f" (p{e['page']})" if e["page"] else "") for e in es[:25]) + (" ..." if len(es) > 25 else ""))
    part = [e for e in els if element_status(outdir, d, e).startswith("read as text")]
    if part: out.append(f"- Partly read: {sum(e['kind'] == 'figure' for e in part)} figure(s) and {sum(e['kind'] == 'equation' for e in part)} equation page(s) were read as TEXT only: " + ", ".join(e["label"] for e in part[:25]) + ". Shapes, trends, colours and exact math structure need an image viewer.")
    if any(e["kind"] == "equation" for e in els): out.append("- Equation text may have lost symbols, signs and fractions. Unverified until viewed.")
    if any(e.get("uncaptioned") for e in els): out.append("- 'Visual pN' items are drawings found by ink detection, with no caption.")
    if any(e["kind"] == "figure" and e.get("viewed") and not e.get("anchored") for e in els): out.append("- Some viewed figures were checked by the code only (no printed labels to quote).")
    out.append("- Detection is by caption and heuristics. Uncaptioned, tiny or raster-only items can still be missed.")
    return "## Limits of this read\n" + "\n".join(out) + "\n"

def cmd_limits(a):
    d = load(a.outdir); print(limits_text(a.outdir, d) or "No tables, figures or equations were inventoried (not a PDF, or none found).")

def cmd_render(a):
    d = load(a.outdir); m = json.loads(rtext(pathlib.Path(a.outdir) / "meta.json"))
    render_pages(a.outdir, d, m["source"]); save(a.outdir, d)
    print(f"rendered pages: {', '.join(sorted(str(p) for p in d.get('codes', {})))}. Open figures/pNN.png with an image viewer tool, read the VIEW CODE.")

def cmd_view(a):
    d = load(a.outdir); e = next((x for x in d.get("elements", []) if x["id"].lower() == a.eid.lower()), None)
    if not e: sys.exit("REFUSE: no element " + a.eid + ". See: status")
    if e.get("no_render"): sys.exit("REFUSE: images inside this file type are not rendered. Open the original file to look at them, and list them under 'Not read:'.")
    h = d.get("codes", {}).get(str(e["page"]))
    if not h: sys.exit("REFUSE: page not rendered. Run: render")
    if hashlib.sha256((d["salt"] + a.code.strip().lower()).encode()).hexdigest() != h:
        sys.exit("REFUSE: wrong code. Open the image and read the VIEW CODE printed at its top.")
    if len(norm(a.gist).split()) < 8: sys.exit("REFUSE: gist under 8 words. Say what the figure/equation shows, with values.")
    anchors = set(e.get("anchors", []))
    if e["kind"] == "figure" and len(anchors) >= 2:
        toks = {anchor_tok(t) for t in re.findall(r"[^\s,;()\[\]]+", norm(a.gist))}
        hit = {t for t in toks if len(t) >= 2 and hashlib.sha256((d["salt"] + t).encode()).hexdigest()[:16] in anchors}
        if len(hit) < 2:
            sys.exit("REFUSE: the gist must quote at least 2 labels or values that are printed IN the figure (axis labels, numbers). Look at the image again.")
        e["anchored"] = True
    else:
        e["anchored"] = False          # raster figure, equation or table: the code is the only proof
    e["viewed"], e["gist"] = True, norm(a.gist); save(a.outdir, d); print(f"{e['id']} {e['label']} viewed" + ("" if e["anchored"] else " (code only: no printed labels to check)"))

def tail_third(t: str) -> str:
    u = units(norm(t))
    return join_units(u[len(u) * 2 // 3:])

def squash(s: str) -> str:
    """Letters and digits only, lower case. PDF text joins or splits hyphenated words ('ecosystem-level' / 'ecosystemlevel'), so compare without them."""
    t = unicodedata.normalize("NFKC", norm(s)).lower()
    return "".join(ch for ch in t if (ch.isalnum() or unicodedata.category(ch).startswith("M")) and not (0xfe00 <= ord(ch) <= 0xfe0f or 0xe0100 <= ord(ch) <= 0xe01ef))

def clean_phrase(us: list[str], n: int = 8) -> str:
    """The first run of plain prose in the tail (letters only, no symbols or template junk), so a quote is easy to copy and easy to match."""
    cjk = bool(us) and sum(1 for u in us if re.match(rf"[{CJK}]", u)) / len(us) > 0.5
    if cjk:
        run = []
        for u in us:
            run = run + [u] if re.fullmatch(rf"[{CJK}]", u) else []
            if len(run) >= 12: return "".join(run)
        return ""
    core = lambda x: x.rstrip(".,;:")
    ok = lambda x: re.fullmatch(r"[^\W\d_][\w'\u2019-]*[.,;:]?", x) is not None and (len(core(x)) >= 2 or core(x) in ("a", "A", "I"))
    for i in range(len(us) - n + 1):
        win = us[i:i + n]
        if all(ok(x) for x in win) and sum(len(core(x)) >= 3 for x in win) >= n - 3 and any(len(x) > 5 for x in win): return " ".join(win)
    return ""

def tail_hint(t: str, where_only: bool = False) -> str:
    """Where the last third starts. Only the first 3 words are shown (6 are needed), so a quote cannot be built from this line alone. A refusal shows the position only."""
    u = units(norm(t)); k = len(u) * 2 // 3; unit = "characters" if is_cjk(t) else "words"
    pos = f"the last third is {unit} {k + 1}-{len(u)} of {len(u)}"
    return pos if where_only else pos + f"; it starts at: \"{join_units(u[k:k + (4 if is_cjk(t) else 3)])}\""

CJK_RUN = re.compile(rf"[{CJK}]+")

def gist_terms(t: str) -> set:
    """The content terms of a text: words of 4+ letters (not stop words), numbers, and Chinese or Japanese character pairs."""
    t = unicodedata.normalize("NFKC", t).lower(); out = set()
    for w in re.findall(r"[^\W_]+(?:[.,]\d+)*", t):
        if re.search(rf"[{CJK}]", w) or w in STOP: continue
        if len(w) >= 4 or (w.replace(".", "").replace(",", "").isdigit() and len(w) >= 2): out.add(w)
    for run in CJK_RUN.findall(t): out |= {run[i:i + 2] for i in range(len(run) - 1)}
    return out

def common_terms(outdir, d, e) -> set:
    """Terms that appear in over a third of the document's chunks ('model', 'results'). They fit every chunk, so they prove nothing."""
    ch = [c for c in d["chunks"] if c is not e]
    if len(ch) < 6: return set()
    n = {}
    for c in ch:
        for w in gist_terms(chunk_text(outdir, c["id"])): n[w] = n.get(w, 0) + 1
    return {w for w, k in n.items() if k * 3 > len(ch)}

def gist_error(txt: str, quote: str, gist: str, common: set = frozenset()):
    """A gist must be about THIS chunk, in its own words and with its own terms. A generic gist, or one built from the quote alone, is refused.
    Needs 3 shared terms (4 for Chinese or Japanese), and 2 (3) of them from the first two thirds of the chunk and not from the quote."""
    if os.environ.get("RR_GIST_CHECK", "on") == "off": return None
    txt = re.sub(r"(?m)^\[(?:FIGURE TEXT|EQUATION TEXT|TABLE)[^\]]*\]\s*$", "", txt)                    # the tool's own header words ('figure', 'text', 'printed') fit every such chunk
    u = units(norm(txt)); small = len(u) < 120                                              # a small figure has a few words: ask for less, and do not strip its common words
    if small: common = frozenset()
    u = units(norm(txt)); head = gist_terms(join_units(u[: max(len(u) * 2 // 3, 1)])) - gist_terms(quote) - common; g = gist_terms(gist) - common; cj = is_cjk(gist) or is_cjk(txt)
    shared = g & gist_terms(txt); body = g & head; need, need_body = ((4, 3) if cj else (3, 2)) if not small else ((3, 2) if cj else (2, 1))
    have = gist_terms(txt) - common                                                          # a chunk of word fragments ('Un ite d St at es') has no term to share: ask for what it has
    need = min(need, len(have)); need_body = min(need_body, len(head))
    if len(have) < 3: return None            # 2 stray fragments ('ilip', 'olom') are not terms a reader could use: noise, nothing to check.                                                                # nothing to check: the quote proof (6 words, 16 letters, from the last third) stays
    if len(shared) >= need and len(body) >= need_body: return None
    seen = []                                                      # hint: real words and numbers from the body, spread over it, in reading order
    for w in re.findall(r"[^\W_]+(?:[.,]\d+)*", unicodedata.normalize("NFKC", join_units(u[: max(len(u) * 2 // 3, 1)])).lower()):
        if w in head and w not in seen and (w.isalpha() or w.replace(".", "").replace(",", "").isdigit() or re.search(rf"[{CJK}]", w)): seen.append(w)
    ex = [seen[i * len(seen) // 6] for i in range(6)] if len(seen) >= 6 else seen
    return (f"gist is not about this chunk: it shares {len(shared)} term(s) with it ({len(body)} from the body, not the quote); needs {need} and {need_body}. "
            "Read the chunk again. Write the gist with its own terms.")

def mark_one_inner(outdir, d, cid, quote, gist, apply=True):
    """Return an error string, or None after recording. Caller saves."""
    if not all(isinstance(x, str) for x in (cid, quote, gist)): return "id, quote and gist must be text"
    e = next((c for c in d["chunks"] if c["id"] == cid), None)
    if not e: return f"no chunk {cid}"
    if e.get("tries", 0) >= MAX_TRIES: return f"locked: {MAX_TRIES} wrong tries on this chunk. Guessing does not work. Run `extract --force` to start again, then read the chunk"
    i = d["chunks"].index(e)
    q = norm(quote)
    txt = chunk_text(outdir, cid); tail = tail_third(txt); tsq = squash(tail)
    short_tail = not is_cjk(q) and len(tsq) < 16                           # a chart of symbols: its last third holds under 16 letters, so no 16-letter quote exists. The quote must then be the whole last third
    need = 12 if is_cjk(q) else (min(MIN_QUOTE_WORDS, max(len(units(norm(tail))), 1)) if short_tail else MIN_QUOTE_WORDS)
    if ulen(q) < need: return f"quote under {need} " + ("characters" if is_cjk(q) else "words")
    if short_tail:
        if (tsq and squash(q) != tsq) or (not tsq and norm(q) not in norm(tail)): return f"this chunk holds almost no text. Copy its whole last third ({tail_hint(txt, True)})"
    else:
        if len(squash(q)) < 6: return "quote has too few letters or digits to prove anything"             # an empty match would pass anywhere
        if not is_cjk(q) and len(squash(q)) < 16: return "quote has too little text to prove anything: use 6+ real words (16+ letters in all)"       # 'a b c d e f' matches any 6 letters in a chunk
        if any(c["quote"] and squash(c["quote"]) == squash(q) for c in d["chunks"] if c is not e): return "this quote is already used for another chunk"
        if squash(q) not in tsq:                                           # case, hyphens and spacing may differ: the letters must match
            return f"quote is not from the LAST THIRD of this chunk ({tail_hint(txt, True)}). Read it and copy 6+ words from there."
    if ulen(gist) < (10 if is_cjk(gist) else 5): return "gist too short (5 words, or 10 characters in Chinese or Japanese)"
    if ulen(gist) > (150 if is_cjk(gist) else 60): return "gist too long: one sentence, 60 words at most"             # a long list of common words fits every chunk
    if any(c["gist"] and squash(c["gist"]) == squash(gist) for c in d["chunks"] if c is not e): return "this gist is already used for another chunk"
    err = gist_error(txt, q, gist, common_terms(outdir, d, e))
    if err: return err
    if apply:
        e["quote"], e["gist"] = q, norm(gist)
        if os.environ.get("RR_GIST_CHECK", "on") == "off": e["unchecked"] = True               # verify says so: a reader can see the gist check was off
    return None

MAX_TRIES = 10

def mark_one(outdir, d, cid, quote, gist, apply=True):
    """Return an error string, or None after recording. Caller saves. Every refusal counts: after MAX_TRIES wrong tries a chunk locks."""
    err = mark_one_inner(outdir, d, cid, quote, gist, apply)
    e = next((c for c in d["chunks"] if c["id"] == cid), None) if isinstance(cid, str) else None
    if err and apply and e is not None and not err.startswith("locked"): e["tries"] = e.get("tries", 0) + 1
    return err

def cmd_mark(a):
    d = load(a.outdir); err = mark_one(a.outdir, d, a.cid, a.quote, a.gist)
    if err: save(a.outdir, d); sys.exit(f"REFUSE: {err}")
    save(a.outdir, d); print(f"{a.cid} marked" + ("\nALL CHUNKS MARKED. digest.md saved. Next: write notes, then verify." if write_digest(a.outdir, d) else ""))

def cmd_markbatch(a):
    """JSON list of {id, quote, gist}. Every VALID entry is saved. Only the bad ones are listed, each with its reason. Order does not matter:
    each chunk needs its own quote from its own last third, so no chunk can be skipped."""
    raw = sys.stdin.read() if a.file == "-" else rtext(a.file)
    try: items = json.loads(raw)
    except ValueError as ex: sys.exit(f"REFUSE: bad JSON ({ex})")
    if not isinstance(items, list) or not items or not all(isinstance(i, dict) for i in items): sys.exit("REFUSE: send a JSON list with at least one {id, quote, gist}")
    d = load(a.outdir); saved, bad = [], []
    for it in items:
        err = mark_one(a.outdir, d, it.get("id", ""), it.get("quote", ""), it.get("gist", ""))
        (bad.append((it.get("id", "?"), err)) if err else saved.append(it["id"]))
    save(a.outdir, d)
    if bad: sys.exit(f"REFUSE: {len(bad)} of {len(items)} not saved. Saved: {', '.join(saved) or 'none'}.\n" + "\n".join(f"  {i}: {e}" for i, e in bad) + "\nFix only these and send them again.")
    print("marked: " + ", ".join(saved) + ("\nALL CHUNKS MARKED. digest.md saved. Next: write notes, then verify." if write_digest(a.outdir, d) else ""))

def cmd_next(a):
    d = load(a.outdir); todo = [c for c in d["chunks"] if not c["quote"]][: max(a.n, 1)]
    if not todo: print("ALL CHUNKS MARKED. Run verify."); return
    for e in todo:
        t = chunk_text(a.outdir, e["id"]); print(f"--- {e['id']} ({e['words']} words) ---"); print(t); print(f"--- END {e['id']}: quote 6+ words from the last third. {tail_hint(t)} ---")
    print("Now mark each shown chunk: rtplz mark-batch <hash> - with a JSON list of {id, quote, gist}.")

# ---------------------------------------------------------------- facts the TOOL takes from the file (the agent cannot make these up)
AUTHOR_LABEL = re.compile(r"(?im)^[ \t]*(?:authors?|written by|作者|著者|저자)[ \t]*[:：][ \t]*(\S.{2,160})$")
AUTHOR_BY = re.compile(r"(?m)^[ \t]*By[ \t]+([A-Z][\w.\-' ]+(?:,[ \t]*[A-Z][\w.\-' ]+)*(?:[ \t]+and[ \t]+[A-Z][\w.\-' ]+)?)[ \t]*$")

def office_facts(p: pathlib.Path) -> dict:
    import zipfile
    out = {}
    try: z = zipfile.ZipFile(p)
    except (zipfile.BadZipFile, OSError): return out
    with z:
        names = z.namelist(); sl = [n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        if sl: out["pages"] = len(sl); out["page_word"] = "slides"; out["pages_src"] = "slide files in the archive"
        for n in names:
            if not n.endswith(("core.xml", "app.xml", "meta.xml", ".opf")): continue
            try: root = _xml(_zread(z, n))
            except SystemExit: continue
            for e in root.iter():
                k = _local(e.tag); t = (e.text or "").strip()
                if k in ("creator", "initial-creator", "author") and t and "author" not in out: out["author"] = t; out["author_src"] = "document metadata"
                if k == "Pages" and t.isdigit() and int(t) > 0 and "pages" not in out: out["pages"] = int(t); out["pages_src"] = "document metadata (written by the editor that saved it)"
                if k == "document-statistic":
                    v = next((v for kk, v in e.attrib.items() if kk.endswith("page-count")), "")
                    if v.isdigit() and int(v) > 0 and "pages" not in out: out["pages"] = int(v); out["pages_src"] = "document metadata"
                if k in ("created", "date", "creation-date") and t and "created" not in out: out["created"] = t
    return out

def pdf_fields(info: str) -> dict:
    """Pages, Author and CreationDate from `pdfinfo` output. An empty 'Author:' line stays empty: it must not swallow the next line."""
    f = {}; field = lambda k: next((norm(m.group(1)) for m in [re.search(rf"(?m)^{k}:[ \t]*(\S[^\n]*)$", info)] if m), "")
    m = re.search(r"(?m)^Pages:[ \t]*(\d+)", info)
    if m: f["pages"] = int(m.group(1)); f["pages_src"] = "pdfinfo"
    if field("Author"): f["author"] = field("Author"); f["author_src"] = "PDF metadata"
    if field("CreationDate"): f["created"] = field("CreationDate")
    return f

def source_facts(src: pathlib.Path, text: str) -> dict:
    """Title, pages, author, date, words: read from the file's own metadata or its first lines. Where a fact is not stated, say so. Never guess."""
    sx = src.suffix.lower(); f = {"title": title_of(src, text), "words": ulen(text), "kind": "folder" if src.is_dir() else (sx[1:] or "text")}
    if sx == ".pdf":
        f.update(pdf_fields(run(["pdfinfo", str(src)]).stdout))
    elif sx in OFFICE: f.update(office_facts(src))
    elif sx in (".html", ".htm"):
        raw = rtext(src)
        m = re.search(r'(?is)<meta[^>]+name=["\'](?:author|citation_author|dc\.creator)["\'][^>]+content=["\']([^"\']+)', raw) or re.search(r'(?is)<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\'](?:author|citation_author)["\']', raw)
        if m: f["author"] = norm(m.group(1)); f["author_src"] = "page meta tag"
    head = text[:3500]
    if "author" not in f:
        m = AUTHOR_LABEL.search(head) or AUTHOR_BY.search(head)
        if m: f["author"] = norm(m.group(1)); f["author_src"] = "a labelled line near the top of the text"
    if "author" not in f and not src.is_dir() and sx in (".pdf", ".txt", ".md", ".html", ".htm", ".rtf", ".docx", ".odt"):
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]; t0 = f["title"][:25].lower()
        i = next((i for i, ln in enumerate(lines[:40]) if t0 and t0 in ln.lower()), None)
        if i is not None and lines[i + 1:i + 3]:                                         # up to 8 lines, to the abstract: a title can run over 3 lines and the names come after it
            stop = next((j for j, ln in enumerate(lines[i + 1:i + 9]) if re.match(r"(?i)\s*(abstract|introduction|summary|1[ .]+introduction)\b", ln)), 8)
            f["author_lines"] = [ln[:120] for ln in lines[i + 1:i + 1 + stop]] or [ln[:120] for ln in lines[i + 1:i + 3]]
    if f["kind"] not in ("pdf", "docx", "pptx", "odt", "epub", "rtf", "html", "htm") and "pages" not in f: f["pages_src"] = "none: this kind of source has no fixed pages"
    return f

def facts_line(f: dict) -> str:
    pw = f.get("page_word", "pages").capitalize()
    bits = [f"Title: {f['title']}", f"{pw}: {f['pages']}" if "pages" in f else f"{pw}: not available ({f.get('pages_src', 'not stated in the file')})",
            f"Author: {f['author']}" if "author" in f else "Author: not stated in the file metadata or as a labelled line", f"Words: {f['words']:,}"]
    if f.get("created"): bits.append(f"Created: {f['created']}")
    return " | ".join(bits)

def facts_text(outdir, d, m: dict) -> str:
    f = m.get("facts") or {}; done, n = coverage(d)
    if not f: return "FACTS: not recorded for this cache entry. Run extract --force.\n"
    out = ["FACTS (taken from the file by the tool, not written by the agent)", "  " + facts_line(f)]
    if "pages" in f: out.append(f"  {f.get('page_word', 'pages')} counted by: {f['pages_src']}")
    if "author" in f: out.append(f"  author found in: {f['author_src']}")
    elif f.get("author_lines"): out.append("  author UNVERIFIED. The lines under the title are: " + " / ".join(f["author_lines"]) + ". Say 'author not in metadata' and quote these lines. Do not guess.")
    out.append(f"  version evidence: {describe(m)}")
    out.append(f"  read: {done}/{n} chunks, each proved by a quote. {len([e for e in d.get('elements', []) if element_status(outdir, d, e).startswith('NOT READ')])} items NOT READ (see Limits)")
    return "\n".join(out) + "\n"

def cmd_facts(a):
    out = target_dir(a.target); d = load(out); m = json.loads(rtext(pathlib.Path(out) / "meta.json"))
    if a.line: print(facts_line(m.get("facts") or {"title": m["title"], "words": d["words"]})); return
    print(facts_text(out, d, m), end="")
    done, n = coverage(d)
    if done == n:
        print("\nOVERVIEW (one proved line per chunk):"); [print(f"  {c['id']}: {c['gist']}") for c in d["chunks"]]
    else: print(f"\nOVERVIEW: not available. Only {done}/{n} chunks are read. Finish with: rtplz read {a.target}")

def target_dir(arg: str) -> str:
    """A work dir, a hash prefix, or a file name that is already in the cache."""
    hits = [d for d in CACHE.glob(arg + "*") if (d / "ledger.json").exists()] if CACHE.is_dir() and re.fullmatch(r"[0-9a-f]{6,64}", arg) else []
    out = str(hits[0]) if len(hits) == 1 else (arg if (pathlib.Path(arg) / "ledger.json").exists() else str(CACHE / sha_of(find_file(arg, allow_dir=True))[:16]))
    if not (pathlib.Path(out) / "ledger.json").exists(): sys.exit("REFUSE: not read yet. Run: rtplz read " + arg)
    return out

BATCH_CHARS = 24000       # one `read` call shows chunks until this many characters. One tool call per batch, not per chunk.

def digest_text(outdir, d) -> str:
    m = json.loads(rtext(pathlib.Path(outdir) / "meta.json")); n_done, n = coverage(d)
    rows = [f"{c['id']}: {c['gist']}" for c in d["chunks"] if c["quote"]]
    head = f"# {m['title']}\nhash {pathlib.Path(outdir).name} | {describe(m)} | read {n_done}/{n} chunks, every one proved by a quote\n" + (facts_line(m["facts"]) + "\n" if m.get("facts") else "")
    return head + "\n".join(rows) + "\n\n" + (limits_text(outdir, d) or "No tables, figures or equations were inventoried.\n")

def write_digest(outdir, d):
    if coverage(d)[0] == len(d["chunks"]): wtext(pathlib.Path(outdir) / "digest.md", digest_text(outdir, d)); return True
    return False

def cmd_digest(a):
    out = target_dir(a.target)
    d = load(out)
    if not write_digest(out, d): sys.exit(f"REFUSE: read {coverage(d)[0]}/{len(d['chunks'])} chunks. Finish with: rtplz read {a.target}")
    print(rtext(pathlib.Path(out) / "digest.md"), end="")

def cmd_read(a):
    """One entry point. Not read: extract, then show the next batch. Partly read: show the next batch. Fully read: show the digest and stop."""
    src = find_file(a.source, allow_dir=True); out = CACHE / sha_of(src)[:16]
    if not (out / "ledger.json").exists():
        cmd_extract(argparse.Namespace(file=a.source, outdir=None, force=False, layout=False, refs="skip", tables="read", figure_text="on", equation_text="on", visual=False))
    d = load(out); todo = [c for c in d["chunks"] if not c["quote"]]
    if not todo:
        write_digest(out, d)
        print("ALREADY READ. Do not read this source again. Answer from the digest. For detail: rtplz recall <words>.\n"); print(rtext(out / "digest.md"), end=""); return
    size = 0
    for e in todo:
        t = chunk_text(out, e["id"])
        if size and size + len(t) > BATCH_CHARS: break
        size += len(t); print(f"--- {e['id']} ({e['words']} words) ---"); print(t); print(f"--- END {e['id']}: {tail_hint(t)} ---")
    print(f"Mark every chunk shown: rtplz mark-batch {out.name} - with JSON [{{\"id\",\"quote\",\"gist\"}}]. Then run: rtplz read {a.source}")

def cmd_status(a):
    d = load(a.outdir); done = [c for c in d["chunks"] if c["quote"]]
    print(f"coverage {len(done)}/{len(d['chunks'])} chunks, {sum(c['words'] for c in done)}/{d['words']} words")
    missing = [c["id"] for c in d["chunks"] if not c["quote"]]
    if missing: print("missing:", ", ".join(missing))
    print_elements(a.outdir, d, limit=4)
    if unread(a.outdir, d): print("full list of what was not read, and what each needs: rtplz limits <hash>")
    return not missing

CITE = re.compile(r'>\s*"([^"]{20,})"\s*\(([ctfq]\d{3})\)')
REF = re.compile(r"[(（]([ctfq]\d{3})[)）]")

def reextract_error(outdir, meta) -> str:
    """Extract the source again, here and now, and compare every chunk with the cache. Anyone who can write the cache can forge chunks AND their hashes; this check needs the real file."""
    import contextlib, tempfile
    src, opts = pathlib.Path(meta.get("source", "")), meta.get("opts")
    if not opts or not meta.get("chunk_sha"): return "meta.json has no extraction record (a cache from an old version, or edited). Run `extract --force` on the source"
    if not (src.is_file() or src.is_dir()): return f"the source file is gone or is not a regular file ({src}). The cache cannot be checked against it"
    if sha_of(src) != meta.get("sha256"): return "the source file changed since it was read. Read it again"
    with tempfile.TemporaryDirectory() as tmp:
        ns = argparse.Namespace(file=str(src), outdir=str(pathlib.Path(tmp) / "fresh"), force=True, **opts)
        sink = io.StringIO()
        try:
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink): cmd_extract(ns)
        except SystemExit: return "the source could not be extracted again to check the cache"
        fresh = pathlib.Path(ns.outdir) / "chunks"; old = pathlib.Path(outdir) / "chunks"
        a, b = {p.name: p.read_bytes() for p in fresh.glob("*.txt")}, {f"{k[1]}.txt": v for k, v in PIN.items() if k[0] == str(outdir)}
        fl, cl = json.loads(rtext(pathlib.Path(ns.outdir) / "ledger.json")), json.loads(rtext(pathlib.Path(outdir) / "ledger.json"))
    shape = lambda L: ([(c["id"], c["words"]) for c in L["chunks"]], sorted((e["id"], e["kind"]) for e in L.get("elements", [])), L.get("words"))
    if shape(fl) != shape(cl): return "the ledger lists other chunks, words or elements than a fresh extraction of the source. The ledger was changed"
    odd = untrusted_tools(TOOLS_USED)                                                     # meta.json can be forged too: judge the tools used NOW
    if odd: return "the fresh extraction ran with a tool outside the system folders (" + "; ".join(odd) + "). Run verify in your own shell, or set RR_TRUSTED_TOOLS"
    if a.keys() != b.keys(): return "the cache has other chunks than a fresh extraction of the source. The cache was changed"
    diff = sorted(k for k in a if a[k] != b[k])
    return f"chunk(s) {', '.join(x[:-4] for x in diff[:5])} differ from a fresh extraction of the source. The cache was changed" if diff else ""

def cmd_verify(a):
    ok = cmd_status(a); d = load(a.outdir); ids = {c["id"] for c in d["chunks"]}; bad = []; warn = []
    cdir = pathlib.Path(a.outdir) / "chunks"; PIN.clear()
    if cdir.is_symlink() or any(f.is_symlink() for f in cdir.glob("*")): sys.exit("REFUSE: the chunks folder or a chunk file is a link. The cache was changed")
    for f in cdir.glob("*.txt"): PIN[(str(a.outdir), f.stem)] = f.read_bytes()
    text_ids = [c["id"] for c in d["chunks"] if c["id"].startswith("c")]; texts = {i: chunk_text(a.outdir, i) for i in ids}
    clean = lambda t: unicodedata.normalize("NFKC", norm(t)).replace(",", "")
    chunk_nums = {i: numbers_in(texts[i]) for i in ids}; src_nums = set().union(*chunk_nums.values()) if chunk_nums else set(); cited = set()
    meta = json.loads(rtext(pathlib.Path(a.outdir) / "meta.json")); fx = meta.get("facts") or {}
    for cid, want in (meta.get("chunk_sha") or {}).items():                    # a chunk edited after extraction, or a mark that no longer fits its chunk
        got = hashlib.sha256(PIN[(str(a.outdir), cid)]).hexdigest()[:16] if (str(a.outdir), cid) in PIN else ""
        if got != want: bad.append(f"chunk {cid} changed after extraction")
    for c in d["chunks"]:                                                                  # the ledger is a file: run every mark check again, with the same rules as at marking
        if not c["quote"]: continue
        saved = c.get("tries", 0); c["tries"] = 0
        err = mark_one_inner(a.outdir, d, c["id"], c["quote"], c["gist"], apply=False); c["tries"] = saved
        if err and not (c.get("unchecked") and err.startswith("gist is not about")): bad.append(f"{c['id']}: the saved mark fails the mark rules now: {err}")
    if any(not re.fullmatch(r"[a-z]\d{3}", c["id"]) for c in d["chunks"]): bad.append("the ledger holds a chunk id that is not of the form c001. The ledger was changed")
    dflt = {"layout": False, "refs": "skip", "tables": "read", "figure_text": "on", "equation_text": "on", "visual": False}
    odd_opts = {k: v for k, v in (meta.get("opts") or {}).items() if dflt.get(k) != v}
    if odd_opts: warn.append("the source was extracted with non-default options (" + ", ".join(f"{k}={v}" for k, v in odd_opts.items()) + "). Items may be left out on purpose: the notes must still name them after 'Not read:'")
    err = reextract_error(a.outdir, meta)
    if err: (warn if a.trust_cache else bad).append(err + ("" if a.trust_cache else " (--trust-cache skips this check; only your own run of it counts)"))
    odd = untrusted_tools(meta.get("tools") or {})
    if odd: bad.append("the text came from a tool outside the system folders (" + "; ".join(odd) + "). A fake tool could feed any text. Use the system tool, or set RR_TRUSTED_TOOLS to its folder")
    src_path = pathlib.Path(meta.get("source", ""))
    if a.source:
        want = find_file(a.source, allow_dir=True)
        if pathlib.Path(meta.get("source", "")).suffix.lower() != want.suffix.lower(): bad.append(f"the folder was read as a {pathlib.Path(meta.get('source', '')).suffix or 'file without extension'} file ({meta.get('source')}), but {a.source} is {want.suffix or 'a file without extension'}")
        if sha_of(want) != meta.get("sha256"): bad.append(f"this folder was made from another source than {a.source} (hash {meta.get('sha256', '')[:16]}, source {meta.get('source')}). It does not prove a read of {a.source}")
    print(f"source: {meta.get('source')} (sha256 {meta.get('sha256', '')[:16]}). Check that this is the file you asked about, or pass --source <file>")
    off = [c["id"] for c in d["chunks"] if c.get("unchecked")]
    if off and os.environ.get("RR_GIST_CHECK", "on") != "off": bad.append(f"the gist check was OFF when {len(off)} chunk(s) were marked ({', '.join(off[:5])}). Those gists prove nothing. Mark them again")
    for n in a.notes:
        t = rtext(n)
        mp = re.search(r"(?im)(?<![A-Za-z])(?:pages?|slides?)[ \t*_]*[:=][ \t*_]*(\d+)", t)
        if mp and "pages" in fx and int(mp.group(1)) != fx["pages"]: bad.append(f"{n}: notes say {mp.group(1)} pages, the file has {fx['pages']} ({fx['pages_src']})")
        elif mp: a.allow.append(mp.group(1))
        if "pages" in fx and not mp: warn.append(f"{n}: notes give no 'Pages: N' line. Run: rtplz facts {pathlib.Path(a.outdir).name} --line")
        for q, cid in CITE.findall(t):
            if cid not in ids or squash(q) not in squash(texts.get(cid, "")): bad.append(f"{n}: quote not found in {cid}: {q[:50]}")
        for r in REF.findall(t):
            if r not in ids: bad.append(f"{n}: cites missing chunk {r}")
        cited |= {r for r in REF.findall(t) + [c for _, c in CITE.findall(t)] if r in ids}
        un = unread(a.outdir, d)
        if un:
            m = re.search(r"(?is)not read:(.*)", t); sect = m.group(1) if m else ""
            for e in un:
                if e["label"] not in sect and e["id"] not in sect: bad.append(f"{n}: notes must list unread {e['label']} ({e['id']}, p{e['page']}) after a line 'Not read:'")
        body_lines = re.split(r"(?i)\bnot read:", t)[0].splitlines()               # the 'Not read:' list is bookkeeping, not a claim
        for ln_no, ln in enumerate(body_lines, 1):
            if fx and ln.strip() == facts_line(fx): continue                     # the tool's own facts line: its numbers come from the file
            refs = [r for r in REF.findall(ln) + [c for _, c in CITE.findall(ln)] if r in ids]
            plain = re.sub(r"\([ctfq]\d{3}\)|\[\[[^\]]*\]\]|\b[ctfq]\d{3}\b", " ", ln)
            for key in sorted(numbers_in(plain)):
                if key in a.allow or any(key == x.rstrip("%") for x in a.allow): continue
                if key not in src_nums: bad.append(f"{n} line {ln_no}: number {key} is not in the source (derived? pass --allow {key}). Line: {ln.strip()[:80]}")
                elif refs and not any(key in chunk_nums[r] for r in refs):
                    where = [i for i in sorted(ids) if key in chunk_nums[i]][:3]
                    bad.append(f"{n} line {ln_no}: number {key} is not in the chunk(s) you cited ({', '.join(refs)}). It appears in: {', '.join(where)}. Line: {ln.strip()[:80]}")
    if a.notes and text_ids and not (cited & set(text_ids)): bad.append("notes cite no chunk. Cite each claim like (c012): notes with no citation prove nothing")
    if a.notes and len(text_ids) >= 6:                                          # long documents: models neglect the middle (arXiv 2410.23609), so check the notes span it
        thirds = [text_ids[i * len(text_ids) // 3:(i + 1) * len(text_ids) // 3] for i in range(3)]
        for name, grp in zip(("first", "middle", "last"), thirds):
            if grp and not (cited & set(grp)): (bad if a.strict else warn).append(f"notes cite nothing from the {name} third of the document ({grp[0]}-{grp[-1]}). Positional-bias risk: add claims from there" + ("" if a.strict else " (use --strict to make this fail)"))
    for w in warn: print("WARN", w)
    for b in bad: print("FAIL", b)
    if not ok or bad: sys.exit(1)
    print("VERIFIED: full coverage, every cited quote is verbatim" + (f", notes cite {len(cited & set(text_ids))} of {len(text_ids)} text chunks" if a.notes else ""))

NUM_RX = re.compile(r"(?<![A-Za-z0-9_.])\d+(?:\.\d+)?(?![A-Za-z0-9_])")

def numbers_in(text: str) -> set[str]:
    """Whole numbers in a text, after NFKC (full-width digits and percent signs become ASCII) and with thousands commas removed. 2 or more digits only."""
    t = unicodedata.normalize("NFKC", norm(text)); t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)
    return {m for m in NUM_RX.findall(t) if len(m.replace(".", "")) >= 2}

def keywords(texts: list[str], n=30):
    """Frequent terms in any script. English stop words are removed. Chinese and Japanese have no spaces, so they use two-character terms."""
    cnt = collections.Counter()
    for t in texts:
        low = unicodedata.normalize("NFKC", t).lower()
        w = re.findall(r"[^\W\d_][\w\-]{2,}", re.sub(rf"[{CJK}]+", " ", low))
        cnt.update(x for x in w if x not in STOP)
        cnt.update(f"{a} {b}" for a, b in zip(w, w[1:]) if a not in STOP and b not in STOP)
        for run in re.findall(rf"[{CJK}]{{2,}}", low): cnt.update(run[i:i + 2] for i in range(len(run) - 1))
    return [k for k, v in cnt.most_common(400) if v >= 3][:n]

def cmd_vault(a):
    if not cmd_status(a): sys.exit("REFUSE: vault only builds after full coverage")
    d = load(a.outdir); texts = {c["id"]: chunk_text(a.outdir, c["id"]).lower() for c in d["chunks"]}
    kws = [k.strip() for k in a.keywords.split(",")] if a.keywords else keywords(list(texts.values()))
    v = pathlib.Path(a.vaultdir); (v / "Keywords").mkdir(parents=True, exist_ok=True); (v / "Papers").mkdir(exist_ok=True)
    title = safe_name(pathlib.Path(d["source"]).stem)
    for k in kws:
        hits = [c for c in d["chunks"] if k.lower() in texts[c["id"]]]
        body = "\n".join(f"- [[{title}#{c['id']}]] {c['gist']}" for c in hits)
        wtext(v / "Keywords" / f"{safe_name(k)}.md", f"# {k}\n\nAppears in {len(hits)} of {len(d['chunks'])} chunks of [[{title}]].\n\n{body}\n")
    secs = "\n".join(f"## {c['id']}\n{c['gist']}\n\n> \"{c['quote']}\" ({c['id']})\n" for c in d["chunks"])
    wtext(v / "Papers" / f"{safe_name(title)}.md", f"---\nsource: {d['source']}\nsha256: {d['sha256']}\nwords: {d['words']}\n---\n# {title}\n\n{limits_text(a.outdir, d)}\n"
        f"Keywords: {' '.join('[['+k+']]' for k in kws)}\n\n{secs}")
    print(f"vault: {len(kws)} keyword notes + 1 paper note in {v}")

HELP = {
 "formats": """Formats: PDF, web page (URL or .html), DOCX, PPTX, ODT, EPUB, RTF, TXT, MD, CSV/TSV/XLSX (row by row, refused over 20,000 rows),
code repository (a folder: secrets left out), EML/MBOX, chat export (.json), logs, OpenAPI/SQL/proto/GraphQL (an index first).
Not read: images, audio, video (give a transcript), archives (unpack first), scans (OCR first).
Figures and equations: the text printed inside them is read as extra chunks (f001.., q001..): axis labels, tick values, heatmap cells, formulas in layout mode.
The picture itself (shapes, trends) and exact math structure still need an image viewer. Raster images with no text layer stay NOT READ.
Languages: Chinese, Japanese, Korean, Russian and other Unicode text work. One Chinese or Japanese character counts as one unit. See README "Languages".""",
 "quotes": """A quote proves you saw the END of a chunk. Take 6+ words from the last third. `next` prints where it starts.
Case, hyphens, spaces and punctuation may differ from the page: PDF text joins and splits words. Do not paraphrase.
Short last chunks are merged into the one before. A reference list at the end of a chunk is fine to quote from.""",
 "notes": """Notes: summary, the claims that matter, every number. Cite each claim (c012). Quote as > "text" (c012).
`verify` checks: every quote exists in its chunk; every number is in the source AND in the chunk you cited; unread items are named after `Not read:`.
Spread claims over the whole document. Models neglect the middle of long texts: `verify` warns (or fails with --strict) if a third has no citation.
A number you worked out yourself: --allow N, and write "derived" beside it.""",
 "limits": """`rtplz limits <hash>` lists every table, figure, equation page, image and skipped file, and what tool each needs.
Tables are read as extra layout chunks. Figures and equations need page images and a vision model: `extract --visual`, open figures/pNN.png, read the VIEW CODE, then `view`.
Name everything still NOT READ in your notes. An agent without vision says so.""",
 "troubleshooting": """REFUSE under N words: scan (needs OCR) or a JavaScript page (save a rendered copy). REFUSE over the word limit: split it, or RR_MAX_WORDS on purpose.
Two-column PDFs can come out scrambled: try `extract --force --layout`. A quote refused as 'not from the last third': use the hint it prints.
rtplz not found: `python -m readthisplz doctor`. CACHED: same bytes already read, use recall, or --force to redo."""}

def cmd_help(a):
    if a.topic in HELP: print(HELP[a.topic]); return
    print("topics: " + " | ".join(HELP) + "\nExample: rtplz help quotes")

OS_HINTS = {
    "Darwin": "macOS:   brew install poppler",
    "Windows": "Windows: scoop install poppler    (or: choco install poppler    or: conda install -c conda-forge poppler)\n         then open a NEW terminal so PATH updates",
    "Linux": "Linux:   sudo apt install poppler-utils    (Fedora: sudo dnf install poppler-utils; Arch: sudo pacman -S poppler)",
}

def poppler_data_found() -> bool:
    return any(pathlib.Path(d).exists() for d in ("/usr/share/poppler", "/usr/local/share/poppler", "/opt/homebrew/share/poppler", "/usr/share/poppler-data"))

def cmd_doctor(a):
    need = {"pdftotext": "text extraction", "pdfinfo": "page counts and titles", "pdffonts": "equation detection", "pdftoppm": "page images"}
    bad = False
    ok = sys.version_info >= (3, 10); bad |= not ok
    print(f"{'ok     ' if ok else 'MISSING'} Python {platform.python_version()} (need 3.10 or newer)")
    missing = []
    for tool, why in need.items():
        path = shutil.which(tool); print(f"{'ok     ' if path else 'MISSING'} {tool:10} {why}" + (f"  [{path}]" if path else "")); 
        if not path: missing.append(tool)
    print(f"{'ok     ' if poppler_data_found() else 'note   '} poppler-data  fonts and encodings for Chinese, Japanese and Korean PDFs" + ("" if poppler_data_found() else " (not found here: only needed if CJK characters come out missing; Linux: apt install poppler-data)"))
    try:
        import PIL; print(f"ok      Pillow {PIL.__version__}  (figure/equation page images, drawing detection)")
    except ImportError:
        print("missing Pillow     optional: pip install pillow  (without it: no --visual, no drawing detection)")
    if missing:
        bad = True; print("\nInstall poppler:\n  " + OS_HINTS.get(platform.system(), "see https://poppler.freedesktop.org").replace("\n", "\n  "))
    print("\nAll required parts found. Next: rtplz install" if not bad else "\nFix the MISSING items, then run: rtplz doctor")
    sys.exit(1 if bad else 0)

AGENT_DIRS = {                      # per the agents' published docs; NOT tested inside those agents
    "agents": (".agents", "skills"),   # shared folder: Codex, Gemini CLI, Cursor, Copilot, OpenCode
    "codex": (".agents", "skills"),
    "gemini": (".gemini", "skills"),
    "cursor": (".cursor", "skills"),
}

def cmd_install(a):
    data = pathlib.Path(__file__).parent / "data"
    if a.to:
        dest = pathlib.Path(a.to).expanduser() / "readthisplz"; dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(data / "SKILL.md", dest / "SKILL.md"); print(f"skill file written: {dest / 'SKILL.md'}")
    elif a.agent in AGENT_DIRS:
        dest = pathlib.Path.home().joinpath(*AGENT_DIRS[a.agent]) / "readthisplz"; dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(data / "SKILL.md", dest / "SKILL.md")
        print(f"skill file written for {a.agent}: {dest / 'SKILL.md'}\nStart a new session. This path follows the agent's docs. It is NOT tested inside {a.agent}.")
    else:
        home = pathlib.Path.home() / ".claude"; sk = home / "skills" / "readthisplz"; cm = home / "commands"
        sk.mkdir(parents=True, exist_ok=True); cm.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(data / "SKILL.md", sk / "SKILL.md")
        for alias in ("rtplz", "plzreadthis"): shutil.copyfile(data / f"{alias}.md", cm / f"{alias}.md")
        print(f"installed for Claude Code:\n  {sk / 'SKILL.md'}\n  {cm / 'rtplz.md'}\n  {cm / 'plzreadthis.md'}\nStart a new Claude Code session. Then type: /rtplz <file>  (or /plzreadthis <file>, or /readthisplz <file>)")
    print("Any agent with a shell can also use the command directly: rtplz --help")

def main():
    p = argparse.ArgumentParser(prog="rtplz", description="Make an agent really read a whole paper. https://github.com/huzlex/readthisplz")
    p.add_argument("--version", action="version", version=f"rtplz {__version__}")
    s = p.add_subparsers(dest="cmd", required=True)
    x = s.add_parser("doctor", help="check Python, poppler and Pillow; print install steps"); x.set_defaults(f=cmd_doctor)
    x = s.add_parser("help", help="detail on demand: formats, quotes, notes, limits, troubleshooting"); x.add_argument("topic", nargs="?"); x.set_defaults(f=cmd_help)
    x = s.add_parser("install", help="install the skill (default: Claude Code, with the /rtplz command)"); x.add_argument("--agent", choices=["claude", *AGENT_DIRS], default="claude"); x.add_argument("--to", help="only write SKILL.md into <dir>/readthisplz/"); x.set_defaults(f=cmd_install)
    x = s.add_parser("extract"); x.add_argument("file"); x.add_argument("outdir", nargs="?"); x.add_argument("--force", action="store_true"); x.add_argument("--layout", action="store_true", help="whole document in layout mode"); x.add_argument("--tables", choices=["read", "skip"], default="read"); x.add_argument("--refs", choices=["skip", "read"], default="skip", help="skip the trailing reference list (named as not read)"); x.add_argument("--figure-text", choices=["on", "off"], default="on", help="read the text printed inside figures"); x.add_argument("--equation-text", choices=["on", "off"], default="on", help="read equations as layout text"); x.add_argument("--visual", action="store_true", help="render figure/equation pages to PNG with a view code"); x.set_defaults(f=cmd_extract)
    x = s.add_parser("read", help="read a source: extract, then one batch per call; when done, print the digest"); x.add_argument("source"); x.set_defaults(f=cmd_read)
    x = s.add_parser("facts", help="pages, author, title, date and an overview, taken from the file and the proved gists"); x.add_argument("target", help="file name or hash"); x.add_argument("--line", action="store_true", help="one line, to paste at the top of notes"); x.set_defaults(f=cmd_facts)
    x = s.add_parser("digest", help="print the saved digest of a fully read source"); x.add_argument("target", help="file name or hash"); x.set_defaults(f=cmd_digest)
    x = s.add_parser("limits"); x.add_argument("outdir", metavar="hash"); x.set_defaults(f=cmd_limits)
    x = s.add_parser("render"); x.add_argument("outdir", metavar="hash"); x.set_defaults(f=cmd_render)
    x = s.add_parser("view"); x.add_argument("outdir", metavar="hash"); x.add_argument("eid"); x.add_argument("--code", required=True); x.add_argument("--gist", required=True); x.set_defaults(f=cmd_view)
    x = s.add_parser("check"); x.add_argument("file"); x.set_defaults(f=cmd_check)
    x = s.add_parser("scan"); x.add_argument("folder"); x.add_argument("--max", type=int, default=200); x.set_defaults(f=cmd_scan)
    x = s.add_parser("list"); x.set_defaults(f=cmd_list)
    x = s.add_parser("recall"); x.add_argument("query", nargs="+"); x.add_argument("-n", type=int, default=5); x.set_defaults(f=cmd_recall)
    x = s.add_parser("mark"); x.add_argument("outdir", metavar="hash"); x.add_argument("cid"); x.add_argument("--quote", required=True); x.add_argument("--gist", required=True); x.set_defaults(f=cmd_mark)
    x = s.add_parser("next"); x.add_argument("outdir", metavar="hash"); x.add_argument("-n", type=int, default=1); x.set_defaults(f=cmd_next)
    x = s.add_parser("mark-batch"); x.add_argument("outdir", metavar="hash"); x.add_argument("file", help="JSON file or - for stdin"); x.set_defaults(f=cmd_markbatch)
    x = s.add_parser("status"); x.add_argument("outdir", metavar="hash"); x.set_defaults(f=lambda a: sys.exit(0 if cmd_status(a) else 1))
    x = s.add_parser("verify"); x.add_argument("outdir", metavar="hash"); x.add_argument("notes", nargs="*"); x.add_argument("--allow", action="append", default=[]); x.add_argument("--trust-cache", action="store_true"); x.add_argument("--source"); x.add_argument("--strict", action="store_true", help="fail (not warn) when the notes skip a third of the document"); x.set_defaults(f=cmd_verify)
    x = s.add_parser("vault"); x.add_argument("outdir", metavar="hash"); x.add_argument("vaultdir"); x.add_argument("--keywords"); x.set_defaults(f=cmd_vault)
    a = p.parse_args()
    if a.cmd not in ("extract", "check", "scan", "list", "recall", "doctor", "install", "help", "read", "digest", "facts"): a.outdir = resolve(a.outdir)
    a.f(a)

if __name__ == "__main__": main()
