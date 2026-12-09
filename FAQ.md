# FAQ

**Why not just ask the agent to read the paper?**
An agent can load a whole PDF and still skim it. It reads the abstract and results, greps the rest, and writes
as if it read everything. Nothing checks it. This skill adds a script that refuses to continue until each chunk has proof of reading.

**What counts as proof?**
A verbatim quote of 6+ words taken from the last third of the chunk, plus a one-sentence gist. To copy the quote, the agent must have seen the end of the chunk.
The script refuses a quote that is not in the chunk, is from the first two thirds, or was used for another chunk.

**Why is a quote from the middle of a chunk refused?**
The quote must come from the last third, so it proves the agent reached the end. `next` and every refusal print the exact words where the last third starts, so nobody has to guess. In two-column PDFs the text can come out interleaved. Try `extract --force --layout` if the last third looks like another section.

**Can the agent cheat?**
It can copy a tail quote without understanding the chunk. The check proves it saw the text. It does not prove understanding.
The number check and the citation rule make a careless summary harder, not impossible.

**Does it work with every model?**
It is plain Python and a text file. Any agent that can read a skill file and run shell commands can use it. I tested it only in Claude Code.
A weaker model may hit more refusals. The refusals are the point.

**Does it cost more tokens?**
Yes, on the first read. The whole paper goes into context, plus a small `mark` call per chunk. After that, `recall` answers from the saved extract with no re-read.

**How does it know a file is new or changed?**
It hashes the bytes (SHA-256). Same bytes means the same paper, even renamed or moved. Different bytes means a new entry, and the old one stays.

**A paper has a new version. What happens?**
The new file has a new hash, so it is read in full. `check` lists the older same-title entry so you can compare. It shows version evidence from the file name, folder and text.
It never decides which is newest.

**What if the file name is the only thing I remember?**
Type the name without the extension. It searches the current folder, then Downloads, Documents and Desktop. Several matches are listed. You pick.

**What does `recall` return?**
The gist, the verbatim quote, the chunk id, and the paper title with version evidence. Use it for questions about papers you already read.

**Why did `recall` find nothing?**
It searches chunks that were read and marked. An unread paper is not searched. No match is not proof the paper lacks the topic.

**What is a WARN at extract time?**
The PDF text looks damaged: lost font glyphs, few words per page, or hyphen breaks. Equations and tables are the usual victims.
Do not present damaged text as read. Say so in the notes.

**It refused my scanned PDF.**
Under 200 words came out, so the PDF is images. Run OCR first, then extract the OCR text.

**Where is my data saved?**
In `~/.claude/readthisplz-cache/`. The skill sends nothing over the network.

**Can I use it without Claude Code?**
Yes. `rtplz` is a normal command line program. Any agent or person with a shell can run the steps. Use `rtplz install --to <dir>` to drop the skill file into another agent's skills folder. I only tested Claude Code.

**Does it work on Windows and macOS?**
It is written to. It uses no shell scripts, reads and writes UTF-8, and makes safe file names. The automated tests pass on all three systems on GitHub Actions. I used it by hand only on Linux, so treat real-world use on macOS and Windows as less proven.

**`rtplz` says command not found.**
Run `python -m readthisplz doctor` (Windows: `py -m readthisplz doctor`). If that works, add Python's scripts folder to PATH, or install with `pipx`.

**`rtplz doctor` says poppler is MISSING.**
Install it with the command that doctor prints for your system, then open a new terminal.

**How do I change the keywords in the vault?**
Pass `--keywords a,b,c` to `vault`. Without it, the script takes the most frequent terms. Choose 15 to 30 terms after reading.

**How do I remove a paper from the cache?**
Delete its folder in `~/.claude/readthisplz-cache/`. `rtplz list` shows the hashes.

**Does it handle tables?**
Partly. Reading-order text scrambles table cells. So each page with a table caption is also extracted in layout mode, as an extra chunk you must read and mark.
Alignment is better, but wide or rotated tables can still break. The number check cannot tell if a value sits in the wrong row.

**Does it handle diagrams and charts?**
Not from text. Text extraction sees the caption and any text labels. Run `extract --visual` and an agent with vision must open each page image and report what it shows.
The VIEW CODE stamped on the image proves the image was opened. Where the figure has printed labels, the gist must also quote 2 of them. Without vision, the figure stays NOT READ and the notes must say so. `limits` tells you which items need an image-viewing tool.

**Does it handle mathematical equations?**
Weakly. Text extraction flattens display equations. Fractions, roots, superscripts and signs can be lost or reordered. Simple inline maths in sentences usually survives.
A model can read a rendered equation image much better than the extracted text, but it can still make errors. Equation pages are treated as unverified until viewed. Cross-check against the surrounding text.

**Why does verify demand a "Not read:" section?**
So a report can never say "fully read" while charts or tables went unseen. Every element still NOT READ must be named.

**Will it find every table and figure?**
No. It finds them by caption and by a math-line heuristic. An uncaptioned figure can be missed. It prints a WARN for captions it could not match.

**What are the limits of this tool?**
See "What you are getting" and "Constraints" in the README. In short: it proves the text, page images and printed labels were seen, never that they were understood. It cannot read figures without a vision model. It cannot OCR scans. Its detection of figures and equations is heuristic.

**What does `limits` print?**
Every figure, equation page, uncaptioned drawing and skipped table, grouped by the extra tool each needs. It is meant to be pasted into your report so the reader knows what was not read.

**Can it read a web page from its address?**
Yes. `rtplz extract https://...` downloads the page into the cache and reads it. Only `http` and `https` work, up to 60 MB. The page is fetched again on every `check`, so a changed page counts as new content. Pages behind a login, or built by JavaScript, give little text and are refused under 200 words.

**Which documents does it read?**
PDF, DOCX, PPTX, ODT, EPUB, RTF, HTML, CSV, TSV, XLSX, TXT and MD. It uses only the Python standard library for the Office formats. Old `.doc`, `.ppt` and `.xls` files are not supported. Save them in the newer format first.

**What happens to the junk on a web page (menus, "related articles", buttons)?**
It is dropped. The reader keeps the page's `<article>` or `<main>` and removes navigation, headers, footers, forms, buttons and any block under a "Related articles" style heading. It also ignores the dates inside those blocks. Image alt text is kept as `[IMAGE: ...]`. This is a heuristic. A page with unusual markup can still leak some junk or lose a real section, so skim the first chunk.

**What happens to images in a Word or PowerPoint file?**
They are counted and listed as "Images xN" under NOT READ. The notes must name them. This tool cannot show you those images. Open the file to look at them.

**Is it safe to point it at a file from the internet?**
It reads the file as data. It never runs macros or scripts. It refuses Office files whose XML declares entities, and files with a part over 40 MB, because those can be decompression bombs. Text inside a document is treated as data, never as instructions.

**Can it read a spreadsheet or a data set?**
Yes: CSV, TSV and XLSX. Each sheet becomes a block with the row and column counts, the column names, and every row. The numbers can then be cited and checked by `verify`. Files over 20,000 rows are refused on purpose: reading them all would cost a lot, and a partial read would fake coverage. This tool makes an agent read the rows. It does not do statistics.

**Why does it refuse a short web page or note?**
The floor is 40 words for web pages and documents, and 200 for PDFs. A near-empty result usually means a page built by JavaScript, or a scan. Below the floor the tool refuses, so an agent cannot "summarise" nothing.

**Can it read a code repository?**
Yes. Give it the folder. It reads the files as one document, README and manifests first. It uses git's ignore rules, so `node_modules`, build output and your `.gitignore` entries are left out. Binary files, images, lock files and files over 1 MB are listed as NOT READ. A repo over 300,000 words is refused instead of cut.

**Will it show my secrets to the agent?**
It tries not to. Files such as `.env`, `*.pem`, `id_rsa` and `credentials.json` are never opened. Lines that look like keys, tokens or passwords are replaced with `[REDACTED possible secret]`, and only their `file:line` is listed. This is pattern matching: a secret in an unusual shape can slip through, and a harmless 64-hex value such as a transaction hash is removed. Do not rely on it as your only protection. Keep real secrets out of repos.

**What about emails, chats and logs?**
Emails (`.eml`, `.mbox`) are read in full, with attachments listed as NOT READ. Chat exports become one line per message. Logs are read as text. Anything over the word limit is refused.

**What about OpenAPI files, SQL schemas and other technical documents?**
They get an index on top: the endpoints, tables or definitions found, so the agent sees the shape first. Then the whole file follows. Importance order is: README and design notes, manifests, docs, source, config, tests.

**Why are audio and video refused?**
This tool reads text. It does not transcribe. Give it a transcript, or a text document that holds the link, and it will read that.

**Does the order I mark chunks matter?**
No. Each chunk needs its own quote from its own last third, so no chunk can be skipped. An earlier version forced order. The test agents found that rule only added friction, so it is gone.

**If one entry in a batch is wrong, is the whole batch lost?**
No. Every valid entry is saved. Only the bad ones are listed, each with its reason, and you resend just those.

**What does `verify` check about numbers now?**
A number must be in the source, and if the line cites a chunk, in **that chunk**. A wrong citation is reported with the chunk where the number really is. A number you computed yourself needs `--allow` and the word "derived".

**Why does `verify` warn about the middle of the document?**
A [2024 study](https://arxiv.org/pdf/2410.23609) reports that models summarise the start and end faithfully and neglect the middle. If your notes cite nothing from a whole third of a long document, `verify` warns. `--strict` makes it fail. This checks that the notes **touch** the middle. It does not prove they understood it.

**What are the three names?**
`readthisplz`, `rtplz` and `plzreadthis` all run the same program, and `/readthisplz`, `/rtplz`, `/plzreadthis` are the same skill in Claude Code.

**Does it work with Chinese, Japanese and Korean?**
Yes. Chinese and Japanese text has no spaces, so the tool counts one unit per character instead of per word. Korean uses spaces, so its words are units. Quotes need at least 12 characters in Chinese and Japanese. See "Languages" in the README for the limits, including the poppler font data that CJK PDFs need.

**Why was the old word count wrong for Chinese?**
It split on spaces. A page of Chinese has none, so a whole page counted as one word. Chunks were one giant piece, the 40-word floor was wrong, and quote matching dropped every non-ASCII letter, which left Chinese quotes empty. An empty quote matches everywhere, so any Chinese quote would have passed. All of that is fixed and has tests.

**Why does `verify` say a number is missing when the digits are in the text?**
`verify` matches whole numbers. `95` is not found inside `195`, and `1,250` equals `1250`. Full-width digits and percent signs (`３０％`) count as ASCII. If a number sits next to a letter (`5K`, `10x`), it is not treated as a number on either side.

**Are rare kanji and the iteration mark counted?**
Yes. All 98,000 Han code points are units, including extensions B to H, radicals, `々`, `〆` and `〇`. Before 0.8.0, about 71% of them were missed. A run of rare kanji such as `𠮷𩸽` counted as one word. A test over every Unicode code point now stops that from coming back.

**What does the script line in `extract` tell me?**
Which script the document is mostly in, and the shares that matter: kanji, hiragana and katakana for Japanese, hanzi and the form for Chinese, hangul for Korean. For Chinese it also says if the text is simplified, traditional or mixed, because quotes must use the same form as the source.

**Why were invisible characters removed from my text?**
Soft hyphens, zero-width spaces and similar marks split words in a way nobody sees, so a copied quote would fail to match. They are removed when the text is extracted, and the count is printed. Nothing visible is changed.

**What are private-use characters?**
Code points that an icon font or an unmapped PDF font uses. They carry no meaning in plain text. If many appear, `extract` warns that those symbols cannot be read.

## Why is the reference list not read?

`extract` cuts a trailing reference list by default. It looks for a `References` or `Bibliography` heading (or `参考文献`, `참고문헌`) in the last 45% of the text, or a run of `[1] [2] ...` entries. It needs 150+ words. The list is named under `Not read:` as "Reference list", so `verify` makes the notes say so. To read it: `rtplz extract <file> --force --refs read`.
On one 10,800-word paper the list was 1,607 words (15%).

## How do I read a source only once?

Run `rtplz read <source>`. When every chunk is marked, the tool saves `digest.md`: one proved gist per chunk, plus what was not read. The next `rtplz read <source>` prints `ALREADY READ` and the digest, not the text. Same bytes, same answer. Changed bytes start a new read.

## What does readthisplz leave out, and why?

Everything left out is named under `Not read:` in the notes, and `verify` fails if the notes do not name it. Nothing is dropped silently.

| Left out | Why | How to include it |
|---|---|---|
| Reference list at the end | It holds citations, not claims of this source. On one paper it was 15% of the words. | `extract --force --refs read` |
| Pictures: figure shapes, trends, colours | Text extraction cannot see them. Only the text printed inside a figure is read. | `extract --visual`, then open each image and run `view` |
| Equation structure | Equation pages are read as layout text. Symbols, signs and fractions can be lost. Treat them as unverified. | View the page image |
| Images, audio, video | There is no text layer. Give a transcript. | Add a transcript file |
| Scanned PDFs | Under 200 words of text means no text layer. The tool refuses instead of faking a read. | Run OCR first |
| Pages built by JavaScript | The saved HTML has no text. The tool refuses. | Save a rendered copy |
| Archives (zip, tar) | They may hold anything. | Unpack, then read the folder |
| Secrets in repos (`.env`, keys, tokens) | A read must never copy a credential into notes. | Not available on purpose |
| Generated and binary files in repos | They hold no author intent. | Name the file directly |
| Sheets over 20,000 rows | A silent cut would fake coverage. | Raise `RR_MAX_ROWS` on purpose |
| Sources over 300,000 words | A partial read would fake coverage. | Split it, or raise `RR_MAX_WORDS` on purpose |
| Captions the detector missed | Detection uses caption text and heuristics. Raster-only and tiny items can be missed. | The tool prints `WARN possible captions not matched` |

What a passing `verify` proves: every chunk was quoted from its last third, every quote exists, every number is in the cited chunk, and every unread item is named. It proves the process ran. It does not prove the notes are good.

## What does a gist have to contain?

A gist must be about its own chunk. The tool counts content terms (words of 4+ letters that are not stop words, numbers, and Chinese or Japanese character pairs). The gist needs 3 terms that are also in the chunk (4 in Chinese or Japanese). At least 2 of them (3 in Chinese or Japanese) must come from the first two thirds of the chunk and not from the quote. A generic gist ("this chunk is about widgets") or a gist copied from the quote is refused. The refusal lists example terms from the body.

This blocks the cheapest fake: copy the last words, write a vague gist. It does not block a program that copies terms from the chunk. Nothing can prove understanding. It makes skimming fail.

## Can a lazy agent fake the reading?

I ran a red team in 2026-12. Lazy Sonnet, Opus and Fable agents tried to reach `ALL CHUNKS MARKED` without reading. Each hole they found is now closed and has a test.

| What the lazy agent did | Fix |
|---|---|
| Pasted the quote words and gist terms that a refusal printed | A refusal shows the word range and counts only. |
| Quote `t i o n o f` (6 single letters) | A quote needs 6+ words and 16+ letters. |
| One gist of common words ("model, data, results") for every chunk | Terms in over a third of the chunks do not count. A repeated gist, or one over 60 words, is refused. |
| Brute-force guessing | 10 wrong tries lock a chunk. |
| Notes with no citation | `verify` fails. |
| `RR_GIST_CHECK=off` | The ledger records it. `verify` fails unless you also set it off. |
| A fake `pdftotext` first on `PATH` | The tool records the program it used. `verify` fails if it is outside the system folders. `RR_TRUSTED_TOOLS` adds a folder. |
| A decoy file extracted into the real folder | A cache folder holds only the source it is named after. |
| Chunk files and hashes overwritten by hand | `verify` extracts the source again and compares every chunk. Missing records, a missing source or a changed source fail too. `--trust-cache` turns that into a warning: only your own run without it counts. |
| `ledger.json` edited (quote `.`, placeholder gists) | `verify` runs every mark check again on every saved entry. |
| An empty batch `[]` that printed `ALL CHUNKS MARKED` | An empty or malformed batch is refused. |

What is left: a program that reads the real chunk text can still write plausible quotes and gists. That program sees what an honest reader sees. Run `verify` yourself, in your own shell, with your own `PATH`. An agent can set the environment variables in its own call.

## How do I check the agent really looked at the file?

Ask for the basics. `rtplz facts <hash>` prints the page count, author, title, date and word count. The tool takes them from the file, not from the agent. If the notes state a different page count, `verify` fails. If the author is not in the file, the tool says so and shows the lines under the title as unverified. It never guesses.
