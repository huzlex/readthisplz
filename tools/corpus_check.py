"""Run readthisplz over a folder of documents and report. For each file:
  read -> mark every chunk with a script (quote from the last third, gist from the chunk's own terms) -> facts -> verify --source.
It checks the TOOL, not an agent: no false alarm from verify's fresh extraction, deterministic extraction, time, and that a forged chunk is caught.
Usage: python3 tools/corpus_check.py <folder> [report.md]     (the files are read, never copied or uploaded)"""
import json, os, pathlib, re, subprocess, sys, tempfile, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
STOP = set("this that with from have were which their there these those been also into than then when where while about would could should such more most other some only over under between".split())

def rt(env, *a, inp=None):
    return subprocess.run([sys.executable, "-m", "readthisplz", *a], input=inp, capture_output=True, text=True, env=env, cwd=str(ROOT))

DF: dict = {}

def one(path, cache):
    DF.clear()
    env = {**os.environ, "PYTHONPATH": str(ROOT), "RR_CACHE": str(cache)}; row = {"file": path.name[-60:]}
    t0 = time.time(); out = rt(env, "read", str(path)).stdout
    m = re.search(r"work dir: \S*/([0-9a-f]{16})", out); row["read_s"] = round(time.time() - t0, 1)
    if not m: row["error"] = "no work dir: " + out[:80].replace("\n", " "); return row
    h = m.group(1)
    tried = set()
    for _ in range(60):
        chunks = re.findall(r"--- ([a-z]\d{3}) \(\d+ words\) ---\n(.*?)\n--- END", out, re.S)
        if not chunks: break
        for _, t in chunks:
            for x in set(re.findall(r"[a-z]{4,}", t.lower())): DF[x] = DF.get(x, 0) + 1
        items = []
        chunks = [(cid, t) for cid, t in chunks if cid not in tried]                      # a chunk gets one try here: every refusal counts toward the lock of 10
        if not chunks: break
        tried |= {cid for cid, _ in chunks}
        for cid, t in chunks:
            w = t.split(); n = len(w); quote = " ".join(w[-12:-4]) if n >= 20 else " ".join(w[-8:])
            if len(re.sub(r"\W", "", quote)) < 16: quote = " ".join(w[-16:])
            t = re.sub(r"(?m)^\[(?:FIGURE TEXT|EQUATION TEXT|TABLE)[^\]]*\]\s*$", "", t)          # the tool ignores its own header words, so do not use them
            body = t[: max(len(t) * 2 // 3, 1)]; qs = set(re.findall(r"[a-z]{4,}", quote.lower()))
            words = [x for x in dict.fromkeys(re.findall(r"[A-Za-z]{4,}", body)) if x.lower() not in STOP and x.lower() not in qs]
            rare = sorted(words, key=lambda x: DF.get(x.lower(), 0))[:9]
            if len(rare) < 4: rare += list(dict.fromkeys(re.findall(r"\d+(?:\.\d+)?", body)))[:8]                  # a chart of numbers: the gist cites its numbers                  # terms found in few chunks pass the common-term filter
            items.append({"id": cid, "quote": quote, "gist": f"{cid} is a chunk that covers " + " ".join(rare)})
        r = rt(env, "mark-batch", h, "-", inp=json.dumps(items))
        row["refused"] = row.get("refused", 0) + (1 if "REFUSE" in r.stderr else 0); out = rt(env, "read", str(path)).stdout
    for attempt in range(1, 6):                                                           # chunks the first gist did not satisfy: try other terms, like an agent that rewrites a refused gist
        miss = re.search(r"missing: (.*)", rt(env, "status", h).stdout)
        if not miss: break
        ids = [x.strip() for x in miss.group(1).split(",") if x.strip()]; items = []
        for cid in ids:
            full = (pathlib.Path(cache) / h / "chunks" / f"{cid}.txt").read_text(); t = re.sub(r"(?m)^\[(?:FIGURE TEXT|EQUATION TEXT|TABLE)[^\]]*\]\s*$", "", full)
            w = full.split(); k = 3 * attempt                                                 # quote windows count words of the whole chunk, header line included, like the tool                                                    # a table caption can repeat words of another chunk: move the quote window on each retry
            lo = len(w) * 2 // 3; st = max(lo, len(w) - 12 - k); quote = " ".join(w[st:st + 8])         # the window moves back on each retry, but never out of the last third
            if len(re.sub(r"\W", "", quote)) < 16 or len(w[st:st + 8]) < 6: quote = " ".join(w[lo:])
            tail3 = " ".join(w[len(w) * 2 // 3:])
            if len(re.sub(r"[^A-Za-z0-9]", "", tail3)) < 16: quote = tail3                       # a chunk of symbols: the tool asks for its whole last third
            body = t[: max(len(t) * 2 // 3, 1)]; qs = set(re.findall(r"[a-z]{4,}", quote.lower()))
            words = [x for x in dict.fromkeys(re.findall(r"[A-Za-z]{4,}", body)) if x.lower() not in STOP and x.lower() not in qs]
            nums = list(dict.fromkeys(re.findall(r"\d+(?:\.\d+)?", body)))
            pick = (words[attempt * 4: attempt * 4 + 8] if len(words) > attempt * 4 + 3 else words[:8]) + nums[: 2 * attempt + 2]
            gist = f"{cid} attempt {attempt} is a chunk that covers " + " ".join(pick)
            if attempt >= 3: gist = f"{cid} says: " + " ".join(t.split()[: 12 + 6 * attempt]) + " " + " ".join(words[:8])            # last resort: the chunk's own opening words (a script may copy text)
            items.append({"id": cid, "quote": quote, "gist": gist})
        rr = rt(env, "mark-batch", h, "-", inp=json.dumps(items))
        if rr.returncode: row["last_refusal"] = " ".join(rr.stderr.split())[:300]
    st = rt(env, "status", h).stdout; row["coverage"] = (re.search(r"coverage (\S+ chunks)", st) or [None, "?"])[1]
    notes = pathlib.Path(tempfile.mkdtemp()) / "n.md"; items = re.findall(r"NOT READ (\S+) ([^:]+):", st)
    more = re.search(r"more NOT READ: (.*?)\. Name every", st); extra = [x.strip() for x in more.group(1).split(",")] if more else []
    fl = rt(env, "facts", h, "--line").stdout.strip()
    notes.write_text(fl + "\nA claim (c001).\n\nNot read: " + ", ".join(["Reference list"] + [f"{i} {lbl}" for i, lbl in items] + [lbl for _, lbl in items] + extra) + "\n")
    t1 = time.time(); v = rt(env, "verify", h, str(notes), "--source", str(path)); row["verify_s"] = round(time.time() - t1, 1)
    for _ in range(6):                                                                   # name every unread item verify asks for, as an agent would
        ask = re.findall(r"notes must list unread (.+?) \((\w+), ", v.stdout)
        if not ask: break
        notes.write_text(notes.read_text().rstrip("\n") + ", " + ", ".join(f"{lbl}, {i}" for lbl, i in ask) + "\n")
        v = rt(env, "verify", h, str(notes), "--source", str(path))
    alarms = [l for l in v.stdout.splitlines() if re.search(r"fresh extraction|differ|cache was|ledger was|outside the system|is a link|changed after", l)]
    row["verify"] = "PASS" if v.returncode == 0 else "FAIL"; row["false_alarms"] = alarms[:2]; row["other_fail"] = [l[:90] for l in v.stdout.splitlines() if l.startswith("FAIL") and l not in alarms][:2]
    c = pathlib.Path(cache) / h / "chunks" / "c001.txt"
    if c.exists():                                                            # forge one chunk: verify must catch it
        c.write_text(c.read_text() + " forged"); f = rt(env, "verify", h, str(notes), "--source", str(path)); row["forgery_caught"] = f.returncode != 0
    return row

def main():
    folder = pathlib.Path(sys.argv[1]); files = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".pdf", ".docx", ".html", ".md", ".txt"))
    rows = []
    for p in files:
        with tempfile.TemporaryDirectory() as cache:
            try: rows.append(one(p, cache))
            except Exception as ex: rows.append({"file": p.name[-60:], "error": repr(ex)[:100]})
        print(rows[-1], flush=True)
    ok = [r for r in rows if r.get("verify") == "PASS" and not r.get("false_alarms") and r.get("forgery_caught")]
    md = [f"# Corpus check: {len(files)} files, {len(ok)} clean", "", "| file | cov | read s | verify s | verify | forgery caught | false alarms |", "|---|---|---|---|---|---|---|"]
    for r in rows: md.append(f"| {r['file']} | {r.get('coverage', '')} | {r.get('read_s', '')} | {r.get('verify_s', '')} | {r.get('verify', r.get('error', ''))} | {r.get('forgery_caught', '')} | {'; '.join(r.get('false_alarms', [])) or '-'} {'; '.join(r.get('other_fail', []))} |")
    if len(sys.argv) > 2: pathlib.Path(sys.argv[2]).write_text("\n".join(md) + "\n")
    print("\n".join(md))
    sys.exit(0 if len(ok) == len(rows) else 1)

if __name__ == "__main__": main()
