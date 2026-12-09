# readthisplz

A skill that makes an AI agent actually read a whole paper, then keeps what it learned so it never has to read it twice.

Three names for the same thing, use whichever you like: **`/readthisplz`**, **`/rtplz`** (short) and **`/plzreadthis`**. Terminal commands: `rtplz`, `plzreadthis` and `readthisplz`.

## Download and install

Four steps. Pick your system for step 1.

**1. Install poppler** (the PDF tools this uses)

| System | Command |
| --- | --- |
| macOS | `brew install poppler` |
| Windows (PowerShell) | `scoop install poppler`  or  `choco install poppler`  or  `conda install -c conda-forge poppler`. Then open a **new** terminal. |
| Ubuntu / Debian | `sudo apt install poppler-utils` |
| Fedora | `sudo dnf install poppler-utils` |
| Arch | `sudo pacman -S poppler` |

You also need Python 3.10 or newer ([python.org](https://www.python.org/downloads/), `brew install python`, or `sudo apt install python3-pip`).

**2. Install readthisplz**

```sh
pipx install git+https://github.com/huzlex/readthisplz      # best: puts `rtplz` on your PATH
# or
pip install git+https://github.com/huzlex/readthisplz
```

On Windows, use `py -m pip install git+https://github.com/huzlex/readthisplz`. If `rtplz` is then "not found", run it as `py -m readthisplz` or add Python's `Scripts` folder to PATH.

*No git or pip URL?* On the GitHub page click **Code, Download ZIP**. Unzip it. Open a terminal in that folder and run `pip install .`.

**3. Check it works**

```sh
rtplz doctor
```

It lists what is found and what is missing, and prints the exact install command for your system.

**4. Add it to your agent**

```sh
rtplz install                          # Claude Code: adds /readthisplz and /rtplz
rtplz install --agent agents           # Codex, Gemini CLI, Cursor, Copilot, OpenCode: ~/.agents/skills (shared folder)
rtplz install --agent gemini           # or: codex, cursor (Gemini: ~/.gemini/skills, Cursor: ~/.cursor/skills)
rtplz install --to ~/my-agent/skills   # any other agent: writes only SKILL.md into <dir>/readthisplz/
```

Start a new agent session. Then type `/rtplz <file>`. Any agent with a shell can also run `rtplz --help` and use the commands directly. The `--agent` folders follow each agent's published docs. **I have not run readthisplz inside Codex, Gemini CLI or Cursor**, so treat them as untested. The `/rtplz` alias is Claude Code only.

**Update:** run the step 2 command again with `pip install -U ...`.
**Remove:** `pip uninstall readthisplz`. Then delete `~/.claude/skills/readthisplz`, `~/.claude/commands/rtplz.md` and, if you want the saved reads gone, `~/.claude/readthisplz-cache`.

**Platform status**

| System | Status |
| --- | --- |
| Linux | 47 tests pass on GitHub Actions (Ubuntu, Python 3.10 and 3.12). Also used by hand. |
| macOS | 47 tests pass on GitHub Actions (Python 3.10 and 3.12). Not used by hand. |
| Windows | 47 tests pass on GitHub Actions (Python 3.10 and 3.12). Not used by hand. |

The tests use small generated PDFs with poppler installed by the workflow. They do not cover real-world PDFs, scans or other agents on macOS and Windows. If something fails for you, open an issue and paste the output of `rtplz doctor`.

## Quick start

```text
/rtplz 2607.12161        # a bare name works: no extension, no path
/rtplz https://arxiv.org/pdf/2607.12161      # a web address works too
/rtplz report.docx       # Word, PowerPoint, OpenDocument, EPUB, RTF, HTML, text
/rtplz results.xlsx      # spreadsheets and CSV data sets, row by row
/rtplz ~/papers          # a folder: finds every paper, shows which are new
```

A bare name searches the current folder first, then Downloads, Documents and Desktop.
If several files match, it lists them and asks. It never guesses.

## What it can read

| Input | How it is read | Not read (named in the report) |
| --- | --- | --- |
| **PDF** | Text in reading order, plus a layout-mode chunk for every table page | Figures, equations, scans (see Constraints) |
| **Web page**, URL or saved `.html` | Uses the page's `<article>` or `<main>`. Menus, footers, buttons and "related articles" blocks are dropped. Tables become `[TABLE]` blocks. Code keeps its indentation. Image descriptions (alt text) appear as `[IMAGE: ...]`. | The images themselves (counted as "Images xN", NOT READ). Pages built by JavaScript. |
| **DOCX** | Paragraphs in order, tables as `[TABLE]` blocks, footnotes | Embedded images, comments, tracked changes, headers and footers |
| **PPTX** | Every slide in order, plus speaker notes | Embedded images, charts, animations |
| **ODT** | Headings and paragraphs | Embedded images |
| **EPUB** | Chapters in reading order, title from the book | Images |
| **RTF** | Text, with accents and quotes decoded. Formatting is dropped. | Tables, images |
| **CSV, TSV** | One `[DATASET name: R rows x C columns]` block: column names, then every row as `a \| b \| c`. Delimiter detected. UTF-8 or Windows-1252. | Files over 20,000 rows are refused, not cut. |
| **XLSX** | One dataset block per sheet, hidden sheets flagged. Sparse cells keep their column. Formulas show their stored value. | Charts and images (counted as "Charts/images xN", NOT READ). Dates are shown as stored numbers. |
| **Code repository** (a folder) | One document: README and manifests first, then docs, source, config, tests. Uses git's ignore rules. Every file gets a `=== path (N lines) ===` header. | Secret files and secret values (removed on purpose), lock files, binaries, images, files over 1 MB |
| **Email** (`.eml`, `.mbox`) | Headers (From, To, Date, Subject) and body for every message | Attachments (named, NOT READ) |
| **Chat exports** (Telegram, Slack-style `.json`, WhatsApp `.txt`) | One line per message: time, sender, text | Media files |
| **Logs** (`.log`, `.out`, `.jsonl`) | Read as text, up to the word limit | Anything over the limit is refused, not cut |
| **API and database documents** | OpenAPI (JSON or YAML) gets an endpoint index first, then the full spec. SQL, proto and GraphQL get a list of what they define. | |
| **Images, audio, video, archives** | Refused with advice. Images: view them with an agent that can, and list them as NOT READ. Audio and video: give it a transcript, or a text document that holds the link. Archives: unpack first. | |
| **TXT, MD, and source files** | As is | |

A URL is downloaded once into the cache folder (`_web`). Requests to `arxiv.org` are spaced 15 seconds apart, as its `robots.txt` asks, even across separate runs. `rtplz check <url>` downloads it again, so a changed page shows up as new content. Only `http` and `https` are fetched, up to 60 MB. Old `.doc`, `.ppt` and `.xls` files are not supported: save them as DOCX, PPTX, XLSX or PDF first. The row limit protects your token bill and the coverage claim. A partial read of a data set would pretend to be a full one. To change it on purpose, set `RR_MAX_ROWS`.

## Languages and special characters

Chinese, Japanese and Korean work, as do Russian, Greek, accented Latin text and anything else in Unicode. Chinese and Japanese have no spaces between words, so a plain word count would call a whole page one word. This tool counts **reading units**: one kanji, hanzi, hiragana, katakana or bopomofo character is one unit, and every other run of text between spaces (a Korean or Russian word) is one unit. Punctuation (、。「」・，！) is not a unit.

| Character class | How it is handled |
| --- | --- |
| **Kanji and hanzi** | All 98,000 Han code points: the common block, extensions B to H (rare kanji such as `𠮷` and `𩸽`), compatibility ideographs, radicals, the iteration mark `々`, `〆`, `〇`. Each is one unit. |
| **Hiragana and katakana** | Including small kana, the prolonged sound mark `ー`, iteration marks `ゝ ヽ`, phonetic extensions, half-width katakana `ｱｲｳ`, and the Minnan tone letters. A kana plus a separate voicing mark (`か` and `゛`) is joined to `が`. |
| **Bopomofo** | Counted as units. |
| **Hangul** | Words between spaces are units. Decomposed jamo are composed into syllables. |
| **Accents, Cyrillic, Greek, any letter** | Matched as letters. Decomposed and composed forms (`é`) match. |
| **Full-width and half-width forms** | `３０％` equals `30%`, `ＡＢＣ` equals `abc`, `ｱｲｳ` equals `アイウ`. |
| **Maths italics** | `𝜏` matches `τ`, `𝑟` matches `r`. |
| **Invisible characters** | Soft hyphens, zero-width spaces, byte-order marks, control and bidi marks and kanji variation selectors are removed, and `extract` reports how many. |
| **Private-use glyphs** | An icon font or glyphs the PDF could not map. `extract` warns. They cannot be read. |

`extract` prints what it found, for example `script: Japanese (kanji 25%, hiragana 18%, katakana 10%)` or `script: Chinese (simplified, ...)`. The shares are of all letters, so a paper with long English reference lists shows lower numbers.

**How it is proved.** `tests/test_unicode.py` walks **every one of the 1.1 million Unicode code points**. It checks that every kanji, kana, bopomofo and radical code point is a unit, that the punctuation class swallows no letter or digit, that no letter or number of any script can produce an empty quote (an empty quote matches everything), and that characters never merge into one unit. The character ranges are generated from Python's own Unicode data by `tools/gen_unicode_ranges.py`. After you upgrade Python, run it again, then run the tests.

**Limits for these languages**
- **Simplified and traditional Chinese are not converted.** A quote must use the same form as the source. `extract` says which form it sees (`simplified`, `traditional` or `mixed or unclear`). Some documents really do mix them.
- **No word segmentation.** Counting is by character. A dictionary would be needed to split Chinese or Japanese into words.
- **Furigana and ruby text** can appear twice in extracted text (the kanji and its reading). That cannot be undone here.
- **Vertical Japanese text, right-to-left scripts (Arabic, Hebrew), and Thai or other scripts with no word spaces** are untested. Letters are matched correctly, but chunks may be badly ordered.
- **Scanned documents** need OCR first. There is none built in.
- PDFs with Chinese, Japanese or Korean text may need the poppler font data. If characters come out missing, install `poppler-data` (Linux: `apt install poppler-data`). `doctor` reports whether it is present.
- Chinese numerals (三百, 五十) are not numbers to `verify`. Digits are.
- Chinese and Japanese keywords are crude two-character terms. Pass `--keywords` with terms you choose.
- Special glyphs in maths fonts can map to the wrong character inside the PDF (a sum sign came out as `Í` once). The equation chunk says so.
- Tested on real Wikipedia PDF exports in Chinese, Japanese and Korean, plus generated Chinese, Japanese, Korean and Russian text, Word and web files.

## What happens on a read

1. **Check.** The file is hashed. Already read? You get the saved notes and no re-read.
2. **Extract.** The text is split into chunks of about 900 words. Warnings appear if the PDF text is damaged.
2b. **Inventory.** For PDFs it lists every table, figure and equation page. Each table page becomes an extra layout-mode chunk you must read. Figures and equation pages stay NOT READ until viewed.
3. **Read.** The agent gets chunks with `next`, which also prints **where the last third starts**. For each chunk it must submit a quote of 6+ words
   from the last third, plus a one-sentence gist. Case, hyphens, spaces and punctuation may differ from the page (PDF extraction changes them), but the letters must match.
   Invented quotes, quotes from the head of a chunk and reused quotes are refused, with the reason and the hint. Order does not matter: each chunk needs its own tail quote, so none can be skipped.
4. **Notes.** Every claim cites a chunk, like `(c012)`. `verify` fails fake quotes, and numbers that are not in the **chunk you cited** (it tells you where the number really is). It warns when the notes skip a whole third of a long document, because models tend to neglect the middle.
5. **Vault.** An Obsidian vault is written: one note per paper, one note per keyword, linked to the chunks.
6. **Cache.** Everything is saved by file hash. Ask about the paper later with `recall`.

## Commands

| Command | What it does |
| --- | --- |
| `rtplz doctor` | Checks Python, poppler and Pillow. Prints the install command for your system. |
| `rtplz install [--to dir]` | Installs the skill and the `/rtplz` command. |
| `rtplz check <file>` | NEW, CACHED-COMPLETE, or CACHED-PARTIAL. Also lists same-title files with different bytes. |
| `rtplz scan <folder>` | Finds papers, groups same-title files, shows version evidence and what is new. |
| `rtplz read <source>` | The one command to remember. Extracts if new, shows one batch per call, and prints the digest once the source is fully read. A read source is never shown again. |
| `rtplz facts <file or hash>` | Pages (or slides), author, title, date, word count and read coverage, taken from the file by the tool. Adds one proved line per chunk when the read is complete. `--line` gives one line for the top of the notes. |
| `rtplz digest <file or hash>` | Prints the saved digest: one proved line per chunk, plus what was not read. |
| `rtplz extract <file>` | Chunks the text and starts a read. Saved under the file hash. |
| `rtplz next <hash> [-n 3]` | Prints the first unread chunk, or the first N. |
| `rtplz mark <hash> <cid> --quote Q --gist G` | Records proof that the chunk was read. |
| `rtplz mark-batch <hash> <json\|->` | Marks several chunks in one call. Same checks on each entry. Lists **every** problem at once. Saves the good entries before the first bad one. |
| `rtplz render <hash>` | Renders figure and equation pages to PNG, with a random VIEW CODE stamped on each. |
| `rtplz view <hash> <id> --code C --gist G` | Records that a figure or equation page was viewed. The code proves the image was opened. |
| `rtplz limits <hash>` | Lists everything that needs an extra tool (image viewer, math OCR) and the known limits of this read. |
| `rtplz status <hash>` | Coverage: chunks and words read, a short NOT READ summary. The full list is in `limits`. |
| `rtplz help <topic>` | Detail on demand: `formats`, `quotes`, `notes`, `limits`, `troubleshooting`. The skill file stays short and points here. |
| `rtplz verify <hash> notes.md --source <file> [--strict]` | Fails on a gap, a fake quote, a number not in the cited chunk, or an unnamed unread item. It also extracts the source again and compares every chunk, re-checks every saved mark, and fails on a forged cache, a fake tool or another source. Warns on a skipped third. Run it in your own shell. |
| `rtplz vault <hash> <dir> --keywords a,b,c` | Builds the Obsidian vault. Only after 100% coverage. |
| `rtplz recall <words...>` | Searches every chunk already read, across all papers. |
| `rtplz list` | Shows what is cached. |

`<hash>` can be the first few characters of the hash that `extract` prints.

## Tables, figures and equations

- **Tables:** reading-order text scrambles table cells into one value per line. So each table is also extracted in layout mode as a `tNNN` chunk, cut from its caption to the end of the table (not the whole page). If the end is not clear, the whole page is used, so nothing is lost. Use `--tables skip` to drop them.
- **Figures:** text extraction sees only the caption. Run `extract --visual`, open each page image, read the code at its top, then `view`. This needs an agent that can look at images. Drawings with no caption are found by ink detection and listed as `Visual pN`.
- **Equations:** text extraction flattens them. Fractions, roots, signs and subscripts can be lost. Equation pages are detected by a heuristic, listed, and treated as unverified until viewed.
- **Notes must say what was not read.** `verify` fails unless the notes have a `Not read:` section naming every element still NOT READ.

## Versions

`check` and `scan` show version evidence and where they found it: file name, folder name, the start of the text, or the end.
Example: `2 March 2026 [text-start]`. The tool does not pick the newest version. You compare the evidence and choose.

For saved web pages (`.html`), scripts, menus and tags are stripped before reading. Only the top of the page is searched for dates, and a labelled `Published <date>` wins. Dates in a "related posts" list at the bottom are ignored.

## Where things are saved

- Cache: `~/.claude/readthisplz-cache/<hash>/`. Change it with the `RR_CACHE` environment variable.
- The cache never goes into a git repo. Do not copy it into one.

## What you are getting

**Checked by the script (the agent cannot fake these)**
- Every text chunk was seen to its end: a quote from its last third, matching the source letter for letter (case, hyphens and spacing aside), never reused. A tiny last chunk is merged into the one before it.
- Every quote in the notes exists in the chunk it cites. Every number is in the source **and in the chunk cited on the same line**.
- The notes cover the whole document: `verify` warns (`--strict` fails) if a third of it has no citation.
- Every table, figure and equation page found is accounted for: read, viewed, or named under `Not read:`.
- A figure counts as viewed only with the VIEW CODE printed on its page image. Where the figure has printed labels, the gist must also quote at least 2 of them.

**Found and reported to you, but it needs an extra tool.** `rtplz limits <hash>` prints this list. The vault note includes it.

| Item | Needs | Why |
| --- | --- | --- |
| Figures, charts, diagrams | An image-viewing tool (vision model) | Text extraction sees only the caption and any text labels. |
| Equation pages | An image-viewing tool, or a math OCR tool | Extraction flattens fractions, roots, signs and subscripts. |
| Uncaptioned drawings (`Visual pN`) | An image-viewing tool | Found by ink outside text. No caption exists. |
| Tables | Optional: an image-viewing tool | Layout mode keeps rows and columns aligned. Wide or rotated tables can still break. |

## Constraints

These are not fixed, and the tool does not hide them.

1. **Seen is not understood.** The checks prove the agent saw the text, the page image and the printed labels. They cannot prove understanding.
2. **No vision means no figures.** An agent without image input cannot view a figure. The item stays NOT READ, and the notes must say so.
3. **Raster figures cannot be checked by labels.** A figure with no printed text is accepted on the code alone. In one test paper (arXiv 2607.12161), 8 of 11 figures had no printed labels.
4. **Equations stay unverified until viewed.** Even viewed, a model can misread an equation. Cross-check against the surrounding text.
5. **Detection is heuristic.** It uses captions, a 2% ink threshold (`RR_INK_PCT`), math fonts and short math lines. It can miss an uncaptioned or tiny item. It can flag a page that holds no equation. On two test papers the ink detector found no uncaptioned drawing, so its recall is unproven.
6. **Scanned PDFs are refused.** Under 200 words extracted means the pages are images. OCR is not built in. Run OCR first.
7. **Tables cost tokens.** Each table is read twice, once as prose and once in layout mode. Cutting each table out of its page cut the extra table text by 54% on 17 real PDFs (42,422 to 19,378 words). Use `--tables skip` to drop them.
8. **A wrong row passes.** The number check tests that a number is in the source, not that it sits in the right row. Viewing the table page is the only mitigation.
9. **A first read costs the full tokens of the paper.** The saving comes from `recall` afterwards.
10. **Web pages are fetched as a plain browser request would.** Pages behind a login or paywall, and pages built by JavaScript, give little or no text. The tool refuses under 40 words for web pages and documents, and under 200 for PDFs. The fetch does not consult `robots.txt`: it reads only the one address you give it.
11. **Repositories are read, not understood.** The tool makes an agent read every readable file in order. It does not build a map or resolve imports. Use a map tool for navigation. Secret redaction is aggressive on purpose: any 64-hex value (a private key looks exactly like a transaction hash) and any `password = "..."` style assignment is removed. Files over 1 MB are listed as NOT READ. A repo over 300,000 words (about 400k tokens, set `RR_MAX_WORDS`) is refused.
11a. **Data sets are text, not analysis.** The tool makes an agent read every row. It does not compute statistics, and a model reading 20,000 rows can still miss a pattern. Use a data tool for that. XLSX dates appear as serial numbers, and formulas appear as their last stored value.
12. **Documents have no page numbers.** Images inside DOCX, PPTX, ODT and EPUB are listed as NOT READ and cannot be viewed through this tool. Open the file to see them.
13. **Used by hand only on Linux, in Claude Code**, on two text PDFs from arXiv: 2608.22237 ("Read Less, Solve More") and 2607.12161 ("Token Reduction Is Not Cost Reduction"). Not used by hand on macOS, Windows, other agents, scanned files, non-English PDFs or right-to-left layouts.

More answers: [FAQ.md](FAQ.md). Tests: `python3 -m unittest discover -s tests -t .`. License: MIT.
