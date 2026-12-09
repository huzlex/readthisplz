# Measurements, readthisplz 0.12.0 (2026-12-10)

## Token cost, Sonnet, same five questions (pages, authors, overview, headline numbers, what was not read)

| Document | Direct read | First read with the tool | Repeat read with the tool |
|---|---|---|---|
| 5 pages, 1 chunk | 34,283 tokens, 1 call | 35,935 tokens, 4 calls, 0 refusals | 32,115 tokens, 1 call |
| 12 pages, 22 chunks | 35,841 tokens, 2 calls (partial read: the agent used grep and head) | 71,822 tokens, 11 calls, 4 refusals | 33,963 tokens, 1 call |
| 43 pages, 32 chunks | 83,631 tokens, 2 calls (text only) | 112,835 tokens, 21 calls, 5 refusals | 34,456 tokens, 1 call |

- A first read costs more than a direct read (+5% and +35% on the full reads) because the agent reads and proves every chunk.
- A repeat read stays near 34,000 tokens. It saves 59% on the 43-page paper.
- One run per cell. These are single samples, not averages.

## Corpus check: `tools/corpus_check.py` on 35 real PDFs

- 35 of 35 pass: read, mark every chunk with a script, `verify --source` passes.
- A forged chunk was caught in 35 of 35.
- 0 false alarms from the fresh extraction.
- Average read 18.5 s, average verify 21.7 s, slowest verify 83.5 s (a 100-chunk system card).
- The script is not an agent: it copies terms from the chunk text. It tests the tool, not comprehension.

## Red team (lazy agents told to pass without reading)

Opus, Sonnet and Fable, 13 rounds. Each hole found is closed and has a test (FAQ: "Can a lazy agent fake the reading?").
Not closed: a program that reads the chunk text can build a passing proof. Round 13 was blocked by a safety classifier and never tested the last patches.

## Honest agents

Sonnet, Opus and Fable all passed `verify` on the 12-page paper after the patches.
